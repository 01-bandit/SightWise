"""Render the fixed replies into data/tts_cache on the laptop (Piper there takes ~0.1 s a sentence).

The Pi needs minutes for the same work, so it does not pre-render (config.TTS_PREWARM = False).
File names are a hash of voice, speed and text, so the laptop's files are exactly what the Pi looks up.

    python tools/build_tts_cache.py
    rsync -av data/tts_cache/ bandit@10.42.0.254:sightwise/data/tts_cache/
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
from core.assistant import common_replies  # noqa: E402
from modules.alerts import tts  # noqa: E402
from modules.perception import classes  # noqa: E402
from modules.speech import phrases  # noqa: E402


def texts():
    from modules.perception.engine import _say_distance
    out = list(common_replies())
    distances = sorted({_say_distance(k / 2) for k in range(1, 21)})       # about 0.5 ... 10 metres
    for name in classes.CLASSES:
        spoken = phrases.spoken_name(name)
        out.append(f"No {spoken.lower() if spoken != 'TV' else spoken} in view.")     # "is there a ...?"
        for where in ("on your left", "ahead", "on your right"):
            out.append(f"{spoken} {where}.")
            out += [f"{spoken} {where}, {d}." for d in distances]            # "what is in front of me"
    out += ["Yes.", "The camera is not giving pictures right now.", "Unable to identify the currency note.",
            "I can't see a note clearly, hold it closer.",
            # "what is in front of me" with nothing recognised (engine._nothing_seen)
            "I don't see any objects in front.", "The way ahead is clear for about 3 metres.",
            "The way ahead looks clear.", "Something is ahead, maybe a wall."]
    out += [f"Something is {d} ahead, maybe a wall." for d in distances]
    try:                                                                   # currency answers
        from ultralytics import YOLO
        names = YOLO(str(Path(__file__).resolve().parents[1] / "models" / "currency" / "best.pt"), task="classify").names
        for n in names.values():
            denom, _, side = n.partition("_")
            out += [f"This is a {denom} rupee note.", f"You are holding a {denom} rupee note, {side} side."]
    except Exception as e:
        print(f"(currency names unavailable: {e})")
    return out


if __name__ == "__main__":
    before = len(list(config.TTS_CACHE_DIR.glob("*.wav"))) if config.TTS_CACHE_DIR.exists() else 0
    tts.prewarm(texts())
    after = len(list(config.TTS_CACHE_DIR.glob("*.wav")))
    print(f"{config.TTS_CACHE_DIR}: {before} -> {after} sentences")
