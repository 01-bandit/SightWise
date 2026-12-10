"""Render every phrase in the catalog to a WAV clip (plan step 5.2, decision D10 tier 1).

What: for each (phrase_id, text) in modules/speech/phrases.py, write data/clips/<phrase_id>.wav as
22050 Hz, mono, 16-bit signed little-endian (S16_LE): the format sw-reflex and aplay expect.

Why: alerts must start fast and sound clear. Rendering once on the laptop with a good neural voice
means the Pi only has to play a file at run time (no TTS engine in the alert path).

How:
  1. Engine: Piper (offline neural TTS, voice files in models/piper/, gitignored). If Piper or the
     voice is missing, espeak-ng is used instead and the script says so.
  2. Trim silence at the start and end (every millisecond of leading silence delays a warning).
  3. Loudness-normalise: scale each clip so its RMS level is -20 dBFS, but never let the peak go above
     -1 dBFS (no clipping). Then all clips sound equally loud in the headphones.

Usage (repo root):
  ~/.venvs/sw/bin/python tools/generate_clips.py             render all clips
  ~/.venvs/sw/bin/python tools/generate_clips.py --missing   only clips that don't exist yet
  ~/.venvs/sw/bin/python tools/generate_clips.py --check     verify count + format, render nothing
  ~/.venvs/sw/bin/python tools/generate_clips.py --engine espeak
Voice download (once):
  cd models/piper && ~/.venvs/sw/bin/python -m piper.download_voices en_US-lessac-medium
"""

import argparse
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))                 # so "modules" imports work when run as a script

from modules.speech.phrases import PHRASES   # noqa: E402

RATE = 22050
OUT_DIR = ROOT / "data" / "clips"
DEFAULT_VOICE = ROOT / "models" / "piper" / "en_US-lessac-medium.onnx"
TARGET_RMS_DBFS = -20.0
PEAK_LIMIT_DBFS = -1.0
# Warnings (hazard / info classes, floor) are made LOUDER than everything else (user, 2026-12-10):
# -12 dBFS RMS instead of -20 (8 dB, about 1.7x as loud to the ear), peaks rounded off by a soft limiter
# instead of turning the whole clip down. Live Piper speech is around -15 dBFS.
WARNING_RMS_DBFS = -12.0


def is_warning(pid):
    """Phrase IDs that warn: '<hazard or info class>_<side>_<band>' and the floor phrases."""
    from modules.perception import classes
    if pid.startswith("floor_"):
        return True
    cls = pid.rsplit("_", 2)[0]
    ci = classes.CLASSES.get(cls)
    return ci is not None and ci.role in (classes.HAZARD, classes.INFO) and pid.count("_") >= 2


def loud(audio):
    """Scale to WARNING_RMS_DBFS, then soft-limit: y = L*tanh(x/L) is linear for small samples and
    bends smoothly towards L (= PEAK_LIMIT_DBFS) for big ones, so peaks never clip hard."""
    rms = float(np.sqrt(np.mean(audio ** 2))) or 1e-9
    x = audio * (10 ** (WARNING_RMS_DBFS / 20) / rms)
    lim = 10 ** (PEAK_LIMIT_DBFS / 20)
    return lim * np.tanh(x / lim)
SILENCE_THRESHOLD = 0.01                      # |sample| below 1 % of full scale counts as silence
KEEP_SILENCE_S = 0.03                         # keep 30 ms on each side so the start isn't clipped


# ---- engines: text -> (float samples in -1..1, sample rate) -------------------------------------

class PiperEngine:
    name = "piper"

    def __init__(self, voice_path):
        try:
            from piper_tts import PiperVoice          # package name since piper-tts 1.3
        except ImportError:
            from piper import PiperVoice
        self.voice = PiperVoice.load(str(voice_path))
        self.voice_name = Path(voice_path).stem

    def synth(self, text):
        chunks = list(self.voice.synthesize(text))   # one chunk per sentence
        audio = np.concatenate([c.audio_float_array for c in chunks])
        return audio.astype(np.float32), chunks[0].sample_rate


class EspeakEngine:
    name = "espeak-ng"
    voice_name = "en-us+f3"

    def synth(self, text):
        with tempfile.NamedTemporaryFile(suffix=".wav") as f:
            subprocess.run(["espeak-ng", "-v", self.voice_name, "-s", "160", "-w", f.name, text],
                           check=True, capture_output=True)
            return read_wav_float(f.name)


# ---- audio helpers --------------------------------------------------------------------------------

def read_wav_float(path):
    with wave.open(str(path), "rb") as w:
        rate, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        data = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)    # down-mix to mono
    return data, rate


def resample(audio, rate_in, rate_out):
    """Linear-interpolation resampling (only used if a voice is not already 22050 Hz)."""
    if rate_in == rate_out:
        return audio
    n_out = int(round(len(audio) * rate_out / rate_in))
    x_old = np.linspace(0.0, 1.0, len(audio), endpoint=False)
    x_new = np.linspace(0.0, 1.0, n_out, endpoint=False)
    return np.interp(x_new, x_old, audio).astype(np.float32)


def trim(audio, rate):
    loud = np.flatnonzero(np.abs(audio) > SILENCE_THRESHOLD)
    if loud.size == 0:
        return audio
    pad = int(KEEP_SILENCE_S * rate)
    return audio[max(0, loud[0] - pad): loud[-1] + pad]


def normalise(audio):
    """Scale to TARGET_RMS_DBFS, then lower if the peak would pass PEAK_LIMIT_DBFS."""
    rms = float(np.sqrt(np.mean(audio ** 2))) or 1e-9
    gain = 10 ** (TARGET_RMS_DBFS / 20) / rms        # dBFS -> linear: 10^(dB/20)
    peak = float(np.max(np.abs(audio))) * gain
    limit = 10 ** (PEAK_LIMIT_DBFS / 20)
    if peak > limit:
        gain *= limit / peak
    return audio * gain


def write_wav(path, audio):
    pcm = np.clip(np.round(audio * 32767), -32768, 32767).astype("<i2")   # "<i2" = S16_LE
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


# ---- check ----------------------------------------------------------------------------------------

def check(out_dir):
    bad, missing = [], []
    for pid in PHRASES:
        p = out_dir / f"{pid}.wav"
        if not p.exists():
            missing.append(pid)
            continue
        with wave.open(str(p), "rb") as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2) or w.getnframes() == 0:
                bad.append(pid)
    extra = sorted({p.stem for p in out_dir.glob("*.wav")} - set(PHRASES))
    found = len(PHRASES) - len(missing)
    print(f"catalog {len(PHRASES)} phrases, clips found {found}, wrong format {len(bad)}, "
          f"not in catalog {len(extra)}")
    for name, items in (("missing", missing), ("wrong format", bad), ("extra", extra)):
        if items:
            print(f"  {name}: {', '.join(items[:10])}{' ...' if len(items) > 10 else ''}")
    ok = not missing and not bad
    print("CHECK OK" if ok else "CHECK FAILED")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["auto", "piper", "espeak"], default="auto")
    ap.add_argument("--voice", default=str(DEFAULT_VOICE), help="Piper .onnx voice file")
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument("--missing", action="store_true", help="only render clips that don't exist")
    ap.add_argument("--check", action="store_true", help="verify the clips, render nothing")
    ap.add_argument("--louden-warnings", action="store_true",
                    help="re-level the existing warning clips to WARNING_RMS_DBFS, render nothing")
    args = ap.parse_args()
    out_dir = Path(args.out)

    if args.check:
        sys.exit(0 if check(out_dir) else 1)
    if args.louden_warnings:
        n = 0
        for pid in PHRASES:
            p = out_dir / f"{pid}.wav"
            if is_warning(pid) and p.exists():
                audio, rate = read_wav_float(p)
                rms_db = 20 * np.log10(float(np.sqrt(np.mean(audio ** 2))) or 1e-9)
                if rms_db < WARNING_RMS_DBFS - 2:   # already loud: leave it (no second limiter pass)
                    write_wav(p, loud(audio))
                    n += 1
        print(f"re-levelled {n} warning clips to {WARNING_RMS_DBFS} dBFS RMS")
        sys.exit(0)

    engine = None
    if args.engine in ("auto", "piper"):
        try:
            engine = PiperEngine(args.voice)
        except Exception as e:
            if args.engine == "piper":
                sys.exit(f"Piper unavailable: {e}")
            print(f"Piper unavailable ({type(e).__name__}: {e}); FALLING BACK TO espeak-ng")
    if engine is None:
        engine = EspeakEngine()
    print(f"engine: {engine.name}, voice: {engine.voice_name}")

    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    done = 0
    for pid, text in PHRASES.items():
        path = out_dir / f"{pid}.wav"
        if args.missing and path.exists():
            continue
        audio, rate = engine.synth(text)
        clean = trim(resample(audio, rate, RATE), RATE)
        write_wav(path, loud(clean) if is_warning(pid) else normalise(clean))
        done += 1
    dt = time.perf_counter() - t0
    print(f"rendered {done} clips in {dt:.1f} s ({1000 * dt / max(done, 1):.0f} ms per clip) -> {out_dir}")
    check(out_dir)


if __name__ == "__main__":
    main()
