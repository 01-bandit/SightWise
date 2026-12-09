"""Runtime text-to-speech for free text (scene answers, OCR, navigation, replies without a clip).

Why Piper: an intelligibility check with Vosk showed espeak-ng is hard to understand ("alien" voice),
while Piper (an offline neural voice) was transcribed almost word for word. Alerts use pre-rendered
Piper clips (tools/generate_clips.py); this module covers everything that can't be pre-rendered.

How:
  * The Piper voice (config.PIPER_VOICE, ~60 MB) is loaded ONCE, the first time it is needed, and then
    kept in memory; loading takes about a second, synthesising a sentence much less.
  * Text is split into sentences, so the caller can start playing sentence 1 while sentence 2 is still
    being synthesised (modules/alerts/sink.py does that). The user hears the answer sooner.
  * espeak-ng (plain "en-us" voice, 145 words/min) is only the last resort, if Piper or the voice file
    is missing.
"""

import re
import subprocess
import threading
import wave

import numpy as np

import config

_voice = None                      # the loaded PiperVoice, shared by every caller
_voice_failed = False              # don't retry a failed load on every sentence
_lock = threading.Lock()           # one synthesis at a time (onnxruntime session is shared)

# Long-sentence splitting. Piper only returns audio once a whole chunk is synthesised, at about 0.35 s
# of compute per second of speech on the Pi 4 (measured 2026-12-08). A 90-character OCR sentence
# (~5.8 s of speech) therefore waits ~2 s before the first sound. Cutting it at commas lets the first
# piece play while the next is synthesised.
#   MAX_CHUNK_CHARS: sentences longer than this are cut at , ; : (about 3.5 s of speech at our rate).
#   MIN_CHUNK_CHARS: pieces shorter than this are glued back to a neighbour, because a 2-word
#                    chunk spoken alone sounds choppy (Piper ends every chunk with a falling tone).
MAX_CHUNK_CHARS = 60
MIN_CHUNK_CHARS = 20


def split_sentences(text):
    """Split text into chunks for streaming speech: sentences first, then long sentences at commas.

    'Chair ahead. Person on your left.' -> ['Chair ahead.', 'Person on your left.']
    'The label says paracetamol five hundred milligrams, take one tablet twice a day after meals.'
        -> ['The label says paracetamol five hundred milligrams,',
            'take one tablet twice a day after meals.']
    A long sentence without any comma is left whole (cutting mid-phrase would sound wrong).
    """
    chunks = []
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        if not sentence:
            continue
        if len(sentence) <= MAX_CHUNK_CHARS:
            chunks.append(sentence)
            continue
        # Cut after , ; or : followed by a space; the punctuation stays on the left piece, so Piper
        # still makes its short "comma pause" at the end of that piece.
        pieces = re.split(r"(?<=[,;:])\s+", sentence)
        merged = []
        for piece in pieces:
            # Glue a piece onto the previous one while either is too short to stand alone.
            if merged and (len(merged[-1]) < MIN_CHUNK_CHARS or len(piece) < MIN_CHUNK_CHARS):
                merged[-1] = merged[-1] + " " + piece
            else:
                merged.append(piece)
        chunks.extend(merged)
    return chunks


def load_voice():
    """Load the Piper voice once; returns it, or None if Piper/the voice is unavailable."""
    global _voice, _voice_failed
    if _voice is not None or _voice_failed:
        return _voice
    try:
        try:
            from piper import PiperVoice
        except ImportError:
            from piper_tts import PiperVoice
        _voice = PiperVoice.load(str(config.PIPER_VOICE))
        print(f"[TTS] Piper voice loaded: {config.PIPER_VOICE}")
    except Exception as e:
        _voice_failed = True
        print(f"[TTS] Piper unavailable ({type(e).__name__}: {e}); falling back to espeak-ng")
    return _voice


def _write_wav(path, audio_float, rate):
    pcm = np.clip(np.round(audio_float * 32767), -32768, 32767).astype("<i2")  # S16_LE
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())


def render_piper(text, path) -> bool:
    voice = load_voice()
    if voice is None:
        return False
    try:
        try:
            from piper import SynthesisConfig
        except ImportError:
            from piper_tts import SynthesisConfig
        syn = SynthesisConfig(length_scale=config.PIPER_LENGTH_SCALE)   # >1 = slower, clearer
        with _lock:
            chunks = list(voice.synthesize(text, syn_config=syn))
        if not chunks:
            return False
        audio = np.concatenate([c.audio_float_array for c in chunks])
        _write_wav(path, audio, chunks[0].sample_rate)
        return True
    except Exception as e:
        print(f"[TTS] Piper failed: {e}")
        return False


def render_espeak(text, path) -> bool:
    """Last resort: espeak-ng, plain en-us voice (22050 Hz mono 16-bit, its native format)."""
    cmd = ["espeak-ng", "-v", config.ESPEAK_VOICE, "-s", str(config.ESPEAK_RATE), "-w", str(path), text]
    try:
        return subprocess.run(cmd, capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"[TTS] espeak-ng failed: {e}")
        return False


def render(text, path) -> bool:
    """Write `text` as speech to a WAV file: Piper first, espeak-ng if Piper is unavailable."""
    return render_piper(text, path) or render_espeak(text, path)


# ---- sentence cache (2026-12-10, latency) ------------------------------------------------------
# Piper on the busy Pi took 1.2-3.1 s per first sentence. Most replies repeat ("Hello! ...",
# "Safety sensors off. ...", "Person ahead, about 2 metres."), so every rendered sentence is kept
# as a WAV named by a hash of (voice, speed, text). A cache hit costs one file lookup.

def cache_path(text):
    import hashlib
    key = f"{config.PIPER_VOICE.name}|{config.PIPER_LENGTH_SCALE}|{text.strip()}"
    return config.TTS_CACHE_DIR / (hashlib.sha1(key.encode()).hexdigest()[:20] + ".wav")


def cached(text, render_fn=None, mark_busy=True):
    """WAV path for `text`, rendering it into the cache on a miss. None if rendering failed.

    mark_busy: hold the speech_gate busy flag while Piper runs (pauses detection). Only for a
    reply the user is waiting for, never for background pre-rendering.
    """
    import os
    from modules.alerts.speech_gate import GATE
    path = cache_path(text)
    if path.exists() and path.stat().st_size > 44:            # 44 = an empty WAV header
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{threading.get_ident()}.tmp")
    import contextlib
    with (GATE.busy() if mark_busy else contextlib.nullcontext()):
        ok = (render_fn or render_piper)(text, tmp)
    if not ok:
        # Piper failed: speak with espeak-ng this once, but never store it under Piper's cache key.
        tmp.unlink(missing_ok=True)
        once = path.with_suffix(f".{threading.get_ident()}.espeak.wav")
        return once if render_espeak(text, once) else None
    os.replace(tmp, path)                                      # never a half-written WAV in the cache
    _prune()
    return path


def _prune():
    files = list(config.TTS_CACHE_DIR.glob("*.wav"))
    if len(files) <= config.TTS_CACHE_MAX_FILES:
        return

    def mtime(p):
        try:
            return p.stat().st_mtime
        except FileNotFoundError:               # another thread pruned it meanwhile
            return 0.0
    for p in sorted(files, key=mtime)[:len(files) - config.TTS_CACHE_MAX_FILES]:
        p.unlink(missing_ok=True)


def prewarm(texts):
    """Render missing sentences of `texts` into the cache, at the lowest CPU priority.

    Run in a background thread at start-up; after the first boot almost everything is a hit.
    """
    import os
    try:
        os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 19)   # this thread only (Linux)
    except (AttributeError, OSError):
        pass
    done = 0
    for text in texts:
        for sentence in split_sentences(text):
            if not cache_path(sentence).exists():
                cached(sentence, mark_busy=False)   # background work must never pause detection
                done += 1
    if done:
        print(f"[TTS] cache: rendered {done} common sentences")
