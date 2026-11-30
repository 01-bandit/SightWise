"""Microphone input: SPH0645 I2S mic -> Vosk speech-to-text"""

import json
import os
import queue
import subprocess
import threading

import numpy as np
from vosk import Model, KaldiRecognizer, SetLogLevel

SetLogLevel(-1)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(PROJECT_ROOT, "models", "vosk-model-small-en-us-0.15")
ALSA_DEVICE = "plughw:CARD=sph0645"
SAMPLE_RATE = 16000
CHUNK_FRAMES = 4000
GAIN = 1.0


class Microphone:
    def __init__(self, debug=True):
        self.debug = debug
        self.commands = queue.Queue()
        self.is_listening = False
        self.is_paused = False
        self._thread = None
        self._proc = None
        self._model = Model(MODEL_PATH)

    def start(self):
        if self.is_listening:
            return
        self.is_listening = True
        self.is_paused = False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def pause(self):
        """Ignore audio (use while the speaker is talking)."""
        self.is_paused = True

    def resume(self):
        self.is_paused = False

    def get_command(self, timeout=None):
        """Return the next recognized phrase (lowercase), or None."""
        try:
            return self.commands.get(timeout=timeout)
        except queue.Empty:
            return None

    def stop(self):
        self.is_listening = False
        if self._proc:
            self._proc.terminate()
        if self._thread:
            self._thread.join(timeout=2)

    def _loop(self):
        rec = KaldiRecognizer(self._model, SAMPLE_RATE)
        cmd = ["arecord", "-q", "-D", ALSA_DEVICE, "-c", "2",
               "-r", str(SAMPLE_RATE), "-f", "S32_LE", "-t", "raw"]
        self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL)
        chunk_bytes = CHUNK_FRAMES * 8  # 2 channels x 4 bytes
        was_paused = False

        while self.is_listening:
            raw = self._proc.stdout.read(chunk_bytes)
            if len(raw) < chunk_bytes:
                if self.is_listening and self.debug:
                    print("[MIC] Audio stream ended unexpectedly")
                break
            if self.is_paused:
                was_paused = True
                continue
            if was_paused:
                rec.Reset()
                was_paused = False

            left = np.frombuffer(raw, dtype=np.int32)[0::2].astype(np.float64) / 65536.0
            left -= left.mean()
            pcm = np.clip(left * GAIN, -32768, 32767).astype(np.int16).tobytes()

            if rec.AcceptWaveform(pcm):
                text = json.loads(rec.Result()).get("text", "").strip()
                if text:
                    if self.debug:
                        print(f"[MIC] Heard: {text}")
                    self.commands.put(text.lower())

        self.is_listening = False
        self._proc.terminate()


if __name__ == "__main__":
    mic = Microphone()
    mic.start()
    print("Listening... speak now (Ctrl+C to stop)")
    try:
        while True:
            mic.get_command(timeout=1)
    except KeyboardInterrupt:
        pass
    finally:
        mic.stop()
