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
    out = list(common_replies())
    # "what is in front of me" answers: "<name> <where>." and "<name> <where>, about N metres."
    for name in classes.CLASSES:
        spoken = phrases.spoken_name(name)
        for where in ("on your left", "ahead", "on your right"):
            out.append(f"{spoken} {where}.")
    return out


if __name__ == "__main__":
    before = len(list(config.TTS_CACHE_DIR.glob("*.wav"))) if config.TTS_CACHE_DIR.exists() else 0
    tts.prewarm(texts())
    after = len(list(config.TTS_CACHE_DIR.glob("*.wav")))
    print(f"{config.TTS_CACHE_DIR}: {before} -> {after} sentences")
