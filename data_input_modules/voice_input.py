import torch
import numpy as np
import pyaudio
import time
import logging
import webrtcvad
import threading
from speechbrain.inference.interfaces import foreign_class
import speech_recognition as sr

class VoiceInput:
    def __init__(self, mic_device_index=None):
        self.sampling_rate = 16000  # WebRTC VAD and Wav2Vec expect 16 kHz audio
        self.mic_device_index = mic_device_index
        self.audio_folder = "captured_audio"
        self.chunk_size = 320  # for 20 ms at 16 kHz


        # WebRTC Voice Activity Detector
        self.vad = webrtcvad.Vad()
        self.vad.set_mode(1)  # Mode 1 for good balance between sensitivity and noise handling

        # Load the custom classifier for emotion recognition
        self.classifier = foreign_class(
            source="speechbrain/emotion-recognition-wav2vec2-IEMOCAP",
            pymodule_file="custom_interface.py",
            classname="CustomEncoderWav2vec2Classifier"
        )

        self.transcription = None
        self.voice_emotion = None
        self.recording_thread = None
        self.lock = threading.Lock()

    def is_speech(self, audio_chunk):
        return self.vad.is_speech(audio_chunk, self.sampling_rate)

    def _detect_channels(self, p):
        """Auto-detect the number of input channels the device supports."""
        info = p.get_device_info_by_index(self.mic_device_index)
        max_ch = int(info.get("maxInputChannels", 1))
        for ch in [1, max_ch]:
            try:
                p.is_format_supported(self.sampling_rate, input_device=self.mic_device_index,
                                      input_channels=ch, input_format=pyaudio.paInt16)
                return ch
            except Exception:
                continue
        return max_ch

    def record_until_silence(self, silence_threshold=50, min_speech_chunks=15):
        """Record audio, waiting for speech to start then stopping after silence.
        
        silence_threshold: consecutive silent chunks (20ms each) before stopping (50 = 1 second)
        min_speech_chunks: minimum speech chunks required to count as real speech (15 = 300ms)
        """
        p = pyaudio.PyAudio()

        if self.mic_device_index is None:
            self.mic_device_index = p.get_default_input_device_info()['index']

        channels = self._detect_channels(p)
        bytes_per_chunk = self.chunk_size * 2 * channels

        stream = p.open(format=pyaudio.paInt16, channels=channels, rate=self.sampling_rate, input=True,
                        input_device_index=self.mic_device_index, frames_per_buffer=self.chunk_size)

        frames = []
        silent_chunks = 0
        speech_started = False
        speech_chunk_count = 0

        while True:
            audio_chunk = stream.read(self.chunk_size)

            if len(audio_chunk) != bytes_per_chunk:
                break

            if channels > 1:
                samples = np.frombuffer(audio_chunk, dtype=np.int16)
                mono = samples[::channels]
                mono_bytes = mono.tobytes()
            else:
                mono = np.frombuffer(audio_chunk, dtype=np.int16)
                mono_bytes = audio_chunk

            if self.vad.is_speech(mono_bytes, self.sampling_rate):
                frames.append(mono)
                silent_chunks = 0
                speech_started = True
                speech_chunk_count += 1
            else:
                if speech_started:
                    silent_chunks += 1
                    if silent_chunks > silence_threshold:
                        break

        stream.stop_stream()
        stream.close()
        p.terminate()

        if speech_chunk_count < min_speech_chunks:
            return np.array([])

        return np.hstack(frames) if frames else np.array([])

    def analyze_voice_emotion(self):
        """
        Main voice analysis loop running in the background thread.
        """
        while True:
            # Wait until there's speech
            audio_data = self.record_until_silence()

            if audio_data.size == 0:
                continue

            recognizer = sr.Recognizer()
            audio_data_sr = sr.AudioData(audio_data.tobytes(), self.sampling_rate, 2)

            try:
                transcription = recognizer.recognize_google(audio_data_sr)
            except (sr.UnknownValueError, sr.RequestError):
                transcription = None

            signal = torch.tensor(audio_data, dtype=torch.float32).unsqueeze(0)
            out_prob, score, index, text_lab = self.classifier.classify_batch(signal)

            emotion_label = text_lab[0]
            confidence_score = float(score)

            with self.lock:
                self.transcription = transcription
                self.voice_emotion = (emotion_label, confidence_score)

            if transcription:
                logging.info(f"[voice] Heard: {transcription}")
            else:
                logging.debug("[voice] Audio captured but speech not recognized")

    def start_voice_analysis(self):
        """
        Start the voice analysis in a background thread.
        """
        self.recording_thread = threading.Thread(target=self.analyze_voice_emotion)
        self.recording_thread.daemon = True
        self.recording_thread.start()

    def get_results(self):
        """
        Safely access and clear the transcription and voice emotion results.
        Returns (None, None) if no new results are available.
        """
        with self.lock:
            t, e = self.transcription, self.voice_emotion
            self.transcription = None
            self.voice_emotion = None
            return t, e
