import warnings
import os
import sys
import cv2
import threading
import signal
import atexit
import argparse
import time
import logging
from datetime import datetime, timezone
from data_input_modules.text_input import TextInput
from data_input_modules.voice_input import VoiceInput
from data_input_modules.facial_expression_input import FacialInput
from data_fusion_module.fusion import MultiModalFusion
from emotional_memory.memory import EmotionalMemory
from wizard import run_wizard, load_config

logging.basicConfig(level=logging.INFO, format='%(message)s')

warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", category=UserWarning, module="torch")
warnings.filterwarnings("ignore", category=UserWarning, module="speechbrain")

EMOTION_DESCRIPTORS = {
    "happy": "cheerful and upbeat",
    "sad": "subdued or down",
    "angry": "frustrated or irritated",
    "neutral": "calm and neutral",
    "fear": "anxious or uneasy",
    "surprise": "surprised or caught off guard",
    "disgust": "displeased or put off",
}


def emotion_to_text(fused_emotions, dominant, confidence):
    intensity = "mildly" if confidence < 0.5 else "clearly"
    desc = EMOTION_DESCRIPTORS.get(dominant, dominant)
    return f"{dominant} — user appears {intensity} {desc}"


def write_state_file(path, emotion_line):
    tmp = path + ".tmp"
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    content = f"ENEM_ACTIVE|{timestamp}|{emotion_line}\n"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, path)
    except Exception as e:
        logging.error(f"[service] State file write failed: {e}")


def delete_state_file(path):
    try:
        if os.path.exists(path):
            os.remove(path)
            logging.info(f"[service] Cleaned up {path}")
    except Exception:
        pass


class ENEMSystem:
    def __init__(self, mic_device_index=None, camera_index=None):
        self.text_analyzer = TextInput()
        self.voice_analyzer = VoiceInput(mic_device_index=mic_device_index)
        self.facial_analyzer = FacialInput(camera_index=camera_index)
        self.fusion_module = MultiModalFusion()
        self.memory = EmotionalMemory()
        self.voice_emotions = None
        self.transcription = ""
        self.lock = threading.Lock()

        self.voice_analyzer.start_voice_analysis()

    def diagnostics(self):
        logging.info("Running diagnostics...")

        if not os.path.exists('models/distilbert_emotion/pytorch_model.bin'):
            logging.error("Error: Missing text emotion model.")
            return False
        if not os.path.exists('models/voice_emotion/pytorch_model.bin'):
            logging.error("Error: Missing voice emotion model.")
            return False

        cap = cv2.VideoCapture(self.facial_analyzer.camera_index)
        if not cap.isOpened():
            logging.error("Error: Could not access webcam.")
            cap.release()
            return False
        cap.release()

        logging.info("Diagnostics passed. All systems functional.")
        return True

    def _process_cycle(self):
        """Single processing cycle: fetch voice, analyze, fuse. Returns (transcription, combined, dominant, confidence) or None."""
        transcription, voice_emotions = self.voice_analyzer.get_results()
        if not transcription:
            return None

        logging.info(f"Voice emotion: {voice_emotions}")
        logging.info(f"Transcription: {transcription}")

        text_emotions = {}
        try:
            text_emotions = self.text_analyzer.analyze_text_emotion(transcription)
            logging.info(f"Text emotions: {text_emotions}")
        except Exception as e:
            logging.error(f"Error analyzing text: {e}")

        facial_emotions = {}
        cap = cv2.VideoCapture(self.facial_analyzer.camera_index)
        ret, frame = cap.read()
        if ret:
            try:
                facial_emotions = self.facial_analyzer.analyze_facial_expression(frame)
                logging.info(f"Facial emotions: {facial_emotions}")
            except Exception as e:
                logging.error(f"Error analyzing facial expression: {e}")
        else:
            logging.error("Error: Could not capture webcam feed.")
        cap.release()

        with self.lock:
            combined_emotions = self.fusion_module.fuse_emotions(text_emotions, voice_emotions, facial_emotions)

        dominant_emotion = self.fusion_module.get_dominant_emotion(combined_emotions)
        confidence = combined_emotions.get(dominant_emotion, 0.0)

        logging.info(f"Combined emotions: {combined_emotions}")
        logging.info(f"Dominant emotion: {dominant_emotion} (confidence: {confidence:.2f})")

        try:
            self.memory.store_emotion("user123", combined_emotions)
        except Exception as e:
            logging.error(f"Error storing emotion: {e}")

        return transcription, combined_emotions, dominant_emotion, confidence

    def run(self):
        logging.info("Starting the ENEM system...")
        logging.info("System running. Type 'stop' to quit.")

        while True:
            self._process_cycle()

    def run_service(self, state_file_path, gateway_url=None, gateway_token=None,
                    tts_enabled=False, tts_voice="bf_isabella", tts_lang="b"):
        logging.info("Starting ENEM in service mode...")
        logging.info(f"  State file: {state_file_path}")

        tts = None
        if tts_enabled:
            import tts_player
            tts = tts_player
            logging.info(f"  TTS: enabled (voice={tts_voice}, lang={tts_lang})")
            logging.info("  TTS: warming up Kokoro model (first run may take a few minutes)...")
            tts.speak("CLARA Speech System: ON", voice=tts_voice, lang=tts_lang, blocking=True)

        gateway = None
        if gateway_url:
            from gateway_client import GatewayClient
            gateway = GatewayClient(url=gateway_url, token=gateway_token)
            logging.info(f"  Gateway: {gateway_url}")
            if gateway.connect():
                logging.info("  Gateway connected!")
            else:
                logging.warning("  Gateway connection failed — will retry on first message")

        atexit.register(delete_state_file, state_file_path)
        atexit.register(lambda: gateway.close() if gateway else None)

        write_state_file(state_file_path, "neutral — ENEM starting up, no data yet")
        logging.info("Service running. Speak to send messages to Clara. Ctrl+C to stop.")

        while True:
            result = self._process_cycle()
            if result is None:
                time.sleep(0.1)
                continue

            transcription, combined, dominant, confidence = result
            emotion_line = emotion_to_text(combined, dominant, confidence)
            write_state_file(state_file_path, emotion_line)
            logging.info(f"[service] State: {emotion_line}")

            if gateway and transcription:
                reply = gateway.send_message(transcription, wait_reply=bool(tts))
                if reply and tts:
                    logging.info(f"[service] Clara replied: {str(reply)[:80]}")
                    tts.speak(reply, voice=tts_voice, lang=tts_lang)
                elif reply is True:
                    logging.info(f"[service] Sent to Clara (no TTS): {transcription[:80]}")
                elif reply is None and tts:
                    logging.warning("[service] Message may have been sent but reply was not captured")
                else:
                    logging.warning("[service] Failed to send message to Clara")


def parse_args():
    parser = argparse.ArgumentParser(description="ENEM - Emotional Nuance Engine Model")
    parser.add_argument("--service", action="store_true",
                        help="Run in service mode (background, writes state file, relays voice to Clara)")
    parser.add_argument("--output", type=str,
                        default=os.path.join(os.path.expanduser("~"), ".openclaw", "workspace", "emotional-state.txt"),
                        help="Path to emotional state output file")
    parser.add_argument("--gateway-url", type=str, default=None,
                        help="OpenClaw gateway websocket URL (auto-detected from config if omitted)")
    parser.add_argument("--gateway-token", type=str, default=None,
                        help="Gateway auth token (auto-detected from config if omitted)")
    parser.add_argument("--no-gateway", action="store_true",
                        help="Disable gateway connection (emotion-only mode, no voice relay)")
    parser.add_argument("--tts", action="store_true",
                        help="Enable TTS playback of Clara's replies via Kokoro")
    parser.add_argument("--tts-voice", type=str, default="bf_isabella",
                        help="Kokoro voice (default: bf_isabella). Options: bf_isabella, bf_emma, af_heart, af_bella, af_sarah, am_adam, am_michael, bm_george")
    parser.add_argument("--tts-lang", type=str, default="b",
                        help="Kokoro language (a=American, b=British, default: b)")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()

    config = load_config()
    if not config:
        config = run_wizard()

    if args.service:
        gateway_url = args.gateway_url
        gateway_token = args.gateway_token

        if not args.no_gateway and not gateway_url:
            from gateway_client import load_gateway_config
            gateway_url, gateway_token_auto = load_gateway_config()
            if not gateway_token:
                gateway_token = gateway_token_auto

        enem = ENEMSystem(mic_device_index=config["microphone"], camera_index=config["camera"])

        def handle_shutdown(signum, frame):
            logging.info("\n[service] Shutting down...")
            delete_state_file(args.output)
            sys.exit(0)

        signal.signal(signal.SIGINT, handle_shutdown)
        signal.signal(signal.SIGTERM, handle_shutdown)

        tts_kwargs = dict(tts_enabled=args.tts, tts_voice=args.tts_voice, tts_lang=args.tts_lang)

        if args.no_gateway:
            enem.run_service(args.output, gateway_url=None, gateway_token=None, **tts_kwargs)
        else:
            enem.run_service(args.output, gateway_url=gateway_url, gateway_token=gateway_token, **tts_kwargs)
    else:
        enem = ENEMSystem(mic_device_index=config["microphone"], camera_index=config["camera"])
        enem.run()
