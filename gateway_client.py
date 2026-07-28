import json
import uuid
import threading
import time
import logging
import base64
import os
import platform
from pathlib import Path

try:
    from websockets.sync.client import connect as ws_connect
    from websockets.exceptions import ConnectionClosed
except ImportError:
    ws_connect = None
    ConnectionClosed = Exception

PROTOCOL_VERSION = 3


def _base64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _sign_device_payload(private_key_pem: str, payload: str) -> str:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    key = load_pem_private_key(private_key_pem.encode(), password=None)
    assert isinstance(key, Ed25519PrivateKey)
    sig = key.sign(payload.encode("utf-8"))
    return _base64url_encode(sig)


def _extract_raw_public_key(public_key_pem: str) -> str:
    from cryptography.hazmat.primitives.serialization import (
        Encoding, PublicFormat, load_pem_public_key,
    )
    pub = load_pem_public_key(public_key_pem.encode())
    raw = pub.public_bytes(Encoding.Raw, PublicFormat.Raw)
    return _base64url_encode(raw)


class GatewayClient:
    def __init__(self, url="ws://127.0.0.1:18789", token=None, session_key="main"):
        if ws_connect is None:
            raise RuntimeError("websockets library required: pip install websockets")
        self.url = url.rstrip("/")
        self.token = token
        self.session_key = session_key
        self.ws = None
        self._lock = threading.Lock()
        self._connected = False
        self._msg_id_counter = 0

    def _next_id(self):
        self._msg_id_counter += 1
        return f"enem-{self._msg_id_counter}"

    def _load_device_identity(self):
        state_dir = os.environ.get("OPENCLAW_STATE_DIR",
                                   str(Path.home() / ".openclaw"))
        device_path = os.path.join(state_dir, "identity", "device.json")
        auth_path = os.path.join(state_dir, "identity", "device-auth.json")

        device = auth = None
        try:
            with open(device_path, "r") as f:
                device = json.load(f)
            with open(auth_path, "r") as f:
                auth = json.load(f)
        except Exception as e:
            logging.warning(f"[gateway] Could not load device identity: {e}")
        return device, auth

    def _drain_buffer(self):
        """Drain any accumulated frames from the WebSocket buffer without blocking."""
        drained = 0
        try:
            while True:
                raw = self.ws.recv(timeout=0.05)
                drained += 1
        except Exception:
            pass
        if drained:
            logging.debug(f"[gateway] Drained {drained} stale frames")

    def _is_alive(self):
        """Check if the WebSocket is still open."""
        if not self.ws:
            return False
        try:
            self.ws.ping()
            self.ws.recv(timeout=2)
            return True
        except Exception:
            return False

    def connect(self):
        self._close_quiet()
        try:
            ws_url = self.url + "/gateway"
            ws_url_local = ws_url.replace("127.0.0.1", "localhost")

            self.ws = ws_connect(ws_url_local, open_timeout=10, close_timeout=5,
                                ping_interval=None)

            challenge_raw = self.ws.recv(timeout=10)
            challenge = json.loads(challenge_raw)
            logging.debug(f"[gateway] Received: type={challenge.get('type')} event={challenge.get('event')}")

            if challenge.get("type") != "event" or challenge.get("event") != "connect.challenge":
                logging.error(f"[gateway] Expected connect.challenge, got: {challenge.get('event', challenge.get('type'))}")
                self._close_quiet()
                return False

            nonce = challenge.get("payload", {}).get("nonce", "")

            device, device_auth = self._load_device_identity()
            if not device or not device_auth:
                logging.error("[gateway] No device identity found. Run 'openclaw onboard' first.")
                self._close_quiet()
                return False

            device_id = device["deviceId"]
            private_key_pem = device["privateKeyPem"]
            public_key_pem = device["publicKeyPem"]

            op_token_data = device_auth.get("tokens", {}).get("operator", {})
            auth_token = op_token_data.get("token", "")
            role = op_token_data.get("role", "operator")
            scopes = op_token_data.get("scopes", [])

            signed_at_ms = int(time.time() * 1000)
            scopes_str = ",".join(scopes)
            sign_payload = "|".join([
                "v2", device_id, "cli", "cli", role, scopes_str,
                str(signed_at_ms), auth_token, nonce,
            ])

            signature = _sign_device_payload(private_key_pem, sign_payload)
            public_key_b64url = _extract_raw_public_key(public_key_pem)

            connect_payload = {
                "type": "req",
                "id": self._next_id(),
                "method": "connect",
                "params": {
                    "minProtocol": PROTOCOL_VERSION,
                    "maxProtocol": PROTOCOL_VERSION,
                    "client": {
                        "id": "cli",
                        "version": "1.0.0",
                        "platform": platform.system().lower(),
                        "mode": "cli",
                    },
                    "role": role,
                    "scopes": scopes,
                    "caps": [],
                    "commands": [],
                    "permissions": {},
                    "auth": {"token": auth_token},
                    "locale": "en-US",
                    "userAgent": "enem-voice-bridge/1.0.0",
                    "device": {
                        "id": device_id,
                        "publicKey": public_key_b64url,
                        "signature": signature,
                        "signedAt": signed_at_ms,
                        "nonce": nonce,
                    },
                }
            }

            self.ws.send(json.dumps(connect_payload))

            deadline = time.time() + 10
            while time.time() < deadline:
                remaining = max(0.5, deadline - time.time())
                response_raw = self.ws.recv(timeout=remaining)
                response = json.loads(response_raw)
                rtype = response.get("type")

                if rtype == "res" and response.get("ok") is True:
                    self._connected = True
                    logging.info(f"[gateway] Connected to {ws_url_local}")
                    return True

                if rtype == "res" and "payload" in response:
                    self._connected = True
                    logging.info(f"[gateway] Connected to {ws_url_local}")
                    return True

                if rtype == "res" and "error" in response:
                    error = response.get("error", {})
                    logging.error(f"[gateway] Connection rejected: {error.get('message', json.dumps(error))}")
                    self._close_quiet()
                    return False

                if rtype == "event":
                    continue

            logging.error("[gateway] Connect timed out waiting for handshake response")
            self._close_quiet()
            return False

        except Exception as e:
            logging.error(f"[gateway] Connect failed: {e}")
            self._close_quiet()
            return False

    def _ensure_connected(self):
        """Reconnect if the WebSocket is dead. Returns True if connected."""
        if self._connected and self.ws:
            try:
                self.ws.ping()
                pong = self.ws.recv(timeout=3)
                self._drain_buffer()
                return True
            except Exception:
                logging.warning("[gateway] Connection lost, reconnecting...")
                self._connected = False
                self._close_quiet()

        return self.connect()

    def send_message(self, text, wait_reply=False, reply_timeout=120):
        """Send a message to Clara. Returns reply text if wait_reply=True, else True/None."""
        if not text or not text.strip():
            return None

        with self._lock:
            if not self._ensure_connected():
                logging.error("[gateway] Cannot connect to gateway")
                return None

            try:
                req_id = self._next_id()
                msg = {
                    "type": "req",
                    "method": "chat.send",
                    "id": req_id,
                    "params": {
                        "sessionKey": self.session_key,
                        "message": text.strip(),
                        "idempotencyKey": str(uuid.uuid4())
                    }
                }
                self.ws.send(json.dumps(msg))
                logging.debug(f"[gateway] Sent chat.send id={req_id}")

                deadline = time.time() + 30
                while time.time() < deadline:
                    remaining = max(0.5, deadline - time.time())
                    raw = self.ws.recv(timeout=remaining)
                    response = json.loads(raw)

                    rtype = response.get("type")
                    if rtype == "event":
                        continue

                    if rtype == "res":
                        rid = response.get("id", "")
                        if rid != req_id:
                            logging.debug(f"[gateway] Skipping res for different id={rid}")
                            continue

                        if response.get("ok") is True or "payload" in response:
                            logging.info(f"[gateway] Message accepted: {text[:60]}")
                            if wait_reply:
                                return self._wait_for_reply(reply_timeout)
                            return True
                        else:
                            error = response.get("error", {})
                            logging.error(f"[gateway] Send rejected: {error.get('message', json.dumps(error))}")
                            return None

                logging.error("[gateway] Send timed out waiting for ack")
                return None

            except ConnectionClosed as e:
                logging.error(f"[gateway] Connection closed during send: {e}")
                self._connected = False
                self._close_quiet()
                return None
            except Exception as e:
                logging.error(f"[gateway] Send error: {e}")
                self._connected = False
                self._close_quiet()
                return None

    def _wait_for_reply(self, timeout=120):
        """Listen for the assistant's final reply after chat.send."""
        deadline = time.time() + timeout
        logging.debug(f"[gateway] Waiting for Clara's reply (timeout={timeout}s)...")
        try:
            while time.time() < deadline:
                remaining = max(0.1, deadline - time.time())
                raw = self.ws.recv(timeout=min(remaining, 5.0))
                frame = json.loads(raw)

                if frame.get("type") != "event":
                    logging.debug(f"[gateway] Reply-wait skipping non-event: type={frame.get('type')}")
                    continue

                event_name = frame.get("event", "")
                payload = frame.get("data", frame.get("payload", {}))

                if event_name == "chat":
                    state = payload.get("state")
                    message = payload.get("message")
                    logging.debug(f"[gateway] Chat event: state={state} role={message.get('role') if message else 'n/a'}")

                    if state == "final" and message and message.get("role") == "assistant":
                        content = message.get("content", [])
                        if isinstance(content, list) and content:
                            text = content[0].get("text", "")
                        elif isinstance(content, str):
                            text = content
                        else:
                            text = ""
                        if text:
                            logging.info(f"[gateway] Reply received ({len(text)} chars)")
                            return text
                        logging.warning("[gateway] Final assistant message had no text content")
                        return None

                elif event_name == "agent":
                    phase = payload.get("phase") or payload.get("stream")
                    logging.debug(f"[gateway] Agent event: phase={phase}")

        except Exception as e:
            err_str = str(e).lower()
            if "timed out" in err_str or "timeout" in err_str:
                logging.warning("[gateway] Timed out waiting for Clara's reply")
            else:
                logging.warning(f"[gateway] Reply wait error: {e}")
                self._connected = False
        return None

    def _close_quiet(self):
        try:
            if self.ws:
                self.ws.close()
        except Exception:
            pass
        self.ws = None
        self._connected = False

    def close(self):
        with self._lock:
            self._close_quiet()
            logging.info("[gateway] Disconnected")


def load_gateway_config(config_path=None):
    if not config_path:
        state_dir = os.environ.get("OPENCLAW_STATE_DIR",
                                   str(Path.home() / ".openclaw"))
        config_path = os.path.join(state_dir, "openclaw.json")

    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
        port = config.get("gateway", {}).get("port", 18789)
        token = config.get("gateway", {}).get("auth", {}).get("token")
        return f"ws://127.0.0.1:{port}", token
    except Exception as e:
        logging.warning(f"[gateway] Could not load config from {config_path}: {e}")
        return "ws://127.0.0.1:18789", None
