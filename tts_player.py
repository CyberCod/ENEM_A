import os
import subprocess
import tempfile
import threading
import logging
import re
import wave
import struct

try:
    import pyaudio
    HAS_PYAUDIO = True
except ImportError:
    HAS_PYAUDIO = False

try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False

MAX_TTS_LENGTH = 1500

DEFAULT_KOKORO_PYTHON = os.path.join(
    os.path.expanduser("~"), ".openclaw", "workspace", "kokoro_env", "Scripts", "python.exe"
)
DEFAULT_KOKORO_SCRIPT = os.path.join(
    os.path.expanduser("~"), ".openclaw", "workspace", "kokoro_tts.py"
)


def _strip_markup(text):
    """Remove markdown links, bold/italic markers, and code fences for cleaner speech."""
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    text = re.sub(r'```[^`]*```', '', text, flags=re.DOTALL)
    text = re.sub(r'`([^`]+)`', r'\1', text)
    text = text.replace('**', '').replace('__', '')
    text = text.replace('*', '').replace('_', '')
    text = re.sub(r'\[\[.*?\]\]', '', text)
    return text.strip()


def _play_wav_pyaudio(wav_path):
    """Play a WAV file using pyaudio for reliable Bluetooth/USB audio device support."""
    wf = wave.open(wav_path, 'rb')
    try:
        p = pyaudio.PyAudio()
        try:
            stream = p.open(
                format=p.get_format_from_width(wf.getsampwidth()),
                channels=wf.getnchannels(),
                rate=wf.getframerate(),
                output=True
            )
            chunk = 4096
            data = wf.readframes(chunk)
            while data:
                stream.write(data)
                data = wf.readframes(chunk)
            stream.stop_stream()
            stream.close()
        finally:
            p.terminate()
    finally:
        wf.close()


def _generate_and_play(text, kokoro_python, kokoro_script, voice, lang, timeout=300):
    """Generate WAV via Kokoro subprocess, then play it. Runs in a thread."""
    wav_fd, wav_path = tempfile.mkstemp(suffix=".wav", prefix="enem_tts_")
    os.close(wav_fd)

    try:
        cmd = [kokoro_python, kokoro_script, text, wav_path, voice, lang]
        logging.info(f"[tts] Generating speech ({len(text)} chars, timeout={timeout}s)...")
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=os.path.dirname(kokoro_script)
        )

        if result.returncode != 0:
            logging.error(f"[tts] Kokoro failed (exit {result.returncode}): {result.stderr[:200]}")
            return

        if not os.path.exists(wav_path) or os.path.getsize(wav_path) < 100:
            logging.error("[tts] Kokoro produced no audio")
            return

        logging.info(f"[tts] Playing {os.path.getsize(wav_path)} bytes of audio")

        if HAS_PYAUDIO:
            _play_wav_pyaudio(wav_path)
        elif HAS_WINSOUND:
            winsound.PlaySound(wav_path, winsound.SND_FILENAME)
        else:
            logging.warning("[tts] No audio backend available; skipping playback")

    except subprocess.TimeoutExpired:
        logging.error(f"[tts] Kokoro timed out after {timeout}s")
    except Exception as e:
        logging.error(f"[tts] Playback error: {e}")
    finally:
        try:
            os.unlink(wav_path)
        except Exception:
            pass


def speak(text, kokoro_python=None, kokoro_script=None, voice="bf_isabella", lang="b",
          timeout=300, blocking=False):
    """Speak text using Kokoro TTS. Non-blocking by default; set blocking=True to wait."""
    if not text or not text.strip():
        return

    kokoro_python = kokoro_python or DEFAULT_KOKORO_PYTHON
    kokoro_script = kokoro_script or DEFAULT_KOKORO_SCRIPT

    if not os.path.exists(kokoro_python):
        logging.error(f"[tts] Kokoro Python not found: {kokoro_python}")
        return
    if not os.path.exists(kokoro_script):
        logging.error(f"[tts] Kokoro script not found: {kokoro_script}")
        return

    clean = _strip_markup(text)
    if not clean:
        return

    if len(clean) > MAX_TTS_LENGTH:
        clean = clean[:MAX_TTS_LENGTH - 3] + "..."

    t = threading.Thread(
        target=_generate_and_play,
        args=(clean, kokoro_python, kokoro_script, voice, lang, timeout),
        daemon=True
    )
    t.start()
    if blocking:
        t.join()
    return t
