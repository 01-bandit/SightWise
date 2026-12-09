"""Microphone input: SPH0645 I2S mic -> Vosk speech-to-text.

Recogniser (2026-12-09): the larger Vosk English model (vosk-model-en-us-0.22-lgraph, 128 MB on disk,
~300 MB RAM) in GRAMMAR MODE: Vosk is given the list of SightWise commands (core/commands.py) and
can only answer with one of them, or "[unk]" for anything else. With the old small model and open
dictation, talk around the glasses came out as random sentences ("he can look up the believe") that
were then treated as commands. In grammar mode:
  * "[unk]" words are removed; if nothing is left, the utterance is dropped silently;
  * a result whose average word confidence is under MIN_CONFIDENCE is dropped (logged as rejected);
  * a result must be EXACTLY one complete command phrase. Vosk's grammar mode accepts any sequence
    of the grammar's words, so unrelated talk comes out as word salad from the command vocabulary
    with high confidence (tested: "thank you everyone for coming today" -> "thank you today").
    Exact matching drops all of that silently.
Falls back to the small model, and to open dictation, if the big model or the grammar is missing.
"""

import json
import os
import queue
import subprocess
import threading

import numpy as np
from vosk import Model, KaldiRecognizer, SetLogLevel

import config

SetLogLevel(-1)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_PATH = os.path.join(PROJECT_ROOT, "models", "vosk-model-small-en-us-0.15")   # fallback
BIG_MODEL_PATH = os.path.join(PROJECT_ROOT, "models", "vosk-model-en-us-0.22-lgraph")
MIN_CONFIDENCE = config.VOSK_MIN_CONFIDENCE
ALSA_DEVICE = "plughw:CARD=sph0645"
SAMPLE_RATE = 16000
CHUNK_FRAMES = 4000
GAIN = 1.0


def pick_model_path():
    return BIG_MODEL_PATH if os.path.isdir(BIG_MODEL_PATH) else MODEL_PATH


def parse_result(result, min_conf=None, phrases=None):
    """Vosk result dict -> (text or None, average confidence, reason).

    text is None when the utterance should be ignored: empty, only "[unk]", low confidence, or (when
    a phrase set is given) not exactly one of the phrases.
    """
    min_conf = MIN_CONFIDENCE if min_conf is None else min_conf
    words = [w for w in result.get("result", []) if w.get("word") != "[unk]"]
    if not words:                                  # open dictation (no word list) or nothing heard
        text = " ".join(t for t in result.get("text", "").split() if t != "[unk]").strip()
        return (text or None), (1.0 if text else 0.0), ("ok" if text else "empty")
    conf = sum(w.get("conf", 0.0) for w in words) / len(words)
    text = " ".join(w["word"] for w in words)
    if conf < min_conf:
        return None, conf, "low confidence"
    if phrases is not None and text not in phrases:
        return None, conf, "not a command"
    return text, conf, "ok"


class Microphone:
    def __init__(self, debug=True, deaf_fn=None):
        self.debug = debug
        # deaf_fn() -> True while SightWise itself is talking (speech_gate.GATE.is_deaf): audio is
        # dropped exactly like pause(), so the speaker's voice never reaches the recogniser.
        self.deaf_fn = deaf_fn
        self.commands = queue.Queue()
        self.is_listening = False
        self.is_paused = False
        self._thread = None
        self._proc = None
        self.model_path = pick_model_path()
        self._model = Model(self.model_path)
        self.grammar = None
        if config.VOSK_GRAMMAR:
            from core import commands
            self.grammar = commands.grammar()
        self.phrases = set(self.grammar[:-1]) if self.grammar else None   # without "[unk]"
        print(f"[MIC] Vosk model {os.path.basename(self.model_path)}, "
              + (f"grammar mode ({len(self.grammar) - 1} phrases)" if self.grammar else "open dictation"))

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
        if self.grammar:
            rec = KaldiRecognizer(self._model, SAMPLE_RATE, json.dumps(self.grammar))
        else:
            rec = KaldiRecognizer(self._model, SAMPLE_RATE)
        rec.SetWords(True)                       # per-word confidences, for parse_result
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
            if self.is_paused or (self.deaf_fn is not None and self.deaf_fn()):
                was_paused = True
                continue
            if was_paused:
                rec.Reset()
                was_paused = False

            left = np.frombuffer(raw, dtype=np.int32)[0::2].astype(np.float64) / 65536.0
            left -= left.mean()
            pcm = np.clip(left * GAIN, -32768, 32767).astype(np.int16).tobytes()

            if rec.AcceptWaveform(pcm):
                raw_result = json.loads(rec.Result())
                text, conf, reason = parse_result(raw_result, phrases=self.phrases)
                if text:
                    if self.debug:
                        print(f"[MIC] Heard: {text} (conf {conf:.2f})")
                    self.commands.put(text.lower())
                elif reason != "empty" and self.debug:
                    print(f"[MIC] Ignored ({reason}): {raw_result.get('text', '')!r} (conf {conf:.2f})")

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
