PROJECT_NAME = "SightWise"

# Operating mode
MODE = "outdoor"

# Hardware settings
CAMERA_INDEX = 0

# Safety distance
DANGER_DISTANCE_CM = 100

# Voice settings
SPEECH_RATE = 150
SPEECH_VOLUME = 1.0

# Paths
MODEL_DIR = "models"
DATA_DIR = "data"
LOG_DIR = "data/logs"

# Camera geometry for the hazard scorer (D33: user 1.70 m, camera 13° down; Camera Module 3 FOV)
CAMERA_HEIGHT_M = 1.60
CAMERA_TILT_DEG = 13.0
CAMERA_VFOV_DEG = 41.0
CAMERA_HFOV_DEG = 66.0

# Hazard alerts (plan step 3.4): fire at score >= ON, re-arm below OFF, at most once per object per cooldown
HAZARD_ALERT_ON = 0.6
HAZARD_ALERT_OFF = 0.4
HAZARD_COOLDOWN_S = 8.0

# ---------------------------------------------------------------------------
# Audio output (modules/alerts/sink.py)
# ---------------------------------------------------------------------------
import os as _os
from pathlib import Path as _Path


def _is_raspberry_pi() -> bool:
    """True on the Pi: the device tree names the board model."""
    try:
        return "Raspberry Pi" in _Path("/proc/device-tree/model").read_text(errors="ignore")
    except OSError:
        return False


IS_PI = _is_raspberry_pi()

# ALSA output device for aplay. Pi: the headphone jack (D46). Laptop: None = the desktop's default
# output. Override with the SW_AUDIO_DEVICE environment variable.
AUDIO_DEVICE = _os.environ.get("SW_AUDIO_DEVICE") or ("plughw:Headphones" if IS_PI else None)

# Pre-rendered alert clips: data/clips/<phrase_id>.wav, 22050 Hz mono S16_LE (tools/generate_clips.py)
CLIPS_DIR = _Path(__file__).resolve().parent / "data" / "clips"
CLIP_RATE = 22050

# Free-text speech: Piper neural voice (loaded once at startup, kept in memory). The voice lives in
# models/piper/ (gitignored, ~60 MB, copied to the Pi by tools/deploy.sh). If medium is too slow on
# the Pi 4, en_US-lessac-low is the fallback voice.
PIPER_VOICE = _Path(_os.environ.get("SW_PIPER_VOICE")
                    or _Path(__file__).resolve().parent / "models" / "piper" / "en_US-lessac-medium.onnx")
PIPER_LENGTH_SCALE = 1.1   # 1.0 = normal speed; 1.1 = 10 % slower, a little clearer

# Last-resort speech (espeak-ng) if Piper is missing: plain voice, words per minute
ESPEAK_VOICE = "en-us"
ESPEAK_RATE = 145

# How long a hazard alert stays worth saying: after 1.5 s the scene has changed, so drop it (stale drop)
HAZARD_TTL_MS = 1500

# Downward ultrasonic floor monitor (D47): HC-SR04 tilted 42 deg down at ~1.60 m. Flat floor slant
# range = height / sin(tilt) = 2.39 m. Measure the real tilt on the glasses (docs/bringup.md) and
# update these; sw-reflex reads its own copy in reflex/reflex.ini.
SONAR_TILT_DEG = 42.0
SONAR_HEIGHT_M = 1.60
