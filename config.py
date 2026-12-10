PROJECT_NAME = "SightWise"

# Operating mode
MODE = "indoor"           # start-up model (the demo is indoors); say "outdoor mode" to switch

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
# As built, the camera sits on its side on the glasses (ribbon leaving sideways): frames arrive rotated
# 90 deg, floor on the right. hardware/camera.py turns every frame and still by CAMERA_ROTATION degrees
# clockwise (0, 90, 180 or 270) before anything else sees it, so YOLO, OCR and the logs get upright
# images. The stream becomes portrait (720x1280), so the Camera Module 3's 66 x 41 deg field of view
# swaps: 41 deg across, 66 deg up-down.
CAMERA_ROTATION = 90
STILL_FULL_RES = False          # OCR/currency: False = the stream frame (fast), True = 12 MP still (slow)
_CAM_FOV_WIDE, _CAM_FOV_NARROW = 66.0, 41.0     # Camera Module 3, 16:9 full-FOV mode
_PORTRAIT = CAMERA_ROTATION in (90, 270)
CAMERA_VFOV_DEG = _CAM_FOV_WIDE if _PORTRAIT else _CAM_FOV_NARROW
CAMERA_HFOV_DEG = _CAM_FOV_NARROW if _PORTRAIT else _CAM_FOV_WIDE

# Hazard alerts (plan step 3.4): fire at score >= ON, re-arm below OFF, at most once per object per cooldown
HAZARD_ALERT_ON = 0.6
HAZARD_ALERT_OFF = 0.4
HAZARD_COOLDOWN_S = 8.0
# Repeats of the same (class, side) (modules/perception/hazard.py, 2026-12-09)
HAZARD_ABSENT_RESET_S = 10.0      # announced once while in view; again after 10 s out of view...
HAZARD_REPEAT_CLOSER_M = 0.7      # ...or if it got this much closer
HAZARD_MIN_REPEAT_S = 60.0        # and never the same (class, side) twice within 60 s
HAZARD_REPEAT_CLOSING_MPS = 0.5   # ...or approaches faster than this
# Hazards announced as soon as they are seen (confidence >= HAZARD_MIN_CONF, TRACK_MIN_HITS frames),
# with their side, even when no distance is known: "Stairs ahead." / "Stairs on your left."
ANNOUNCE_ON_SIGHT = ("stairs",)
# Safety-critical classes warn from a lower confidence (user, 2026-12-10): a missed car or stairs costs
# more than an occasional false "Car ahead.". Other hazards keep HAZARD_MIN_CONF.
SAFETY_CRITICAL = ("stairs", "person", "car", "bus", "truck", "motorcycle", "bicycle", "pole")
HAZARD_MIN_CONF_CRITICAL = 0.40
HAZARD_MIN_CONF = 0.5             # detections below this confidence never alert
TRACK_MIN_HITS = 2                # frames in a row before a track counts (warnings while walking)
FRONT_SENSOR_MAX_AGE_S = 0.5      # front ultrasonic reading older than this is ignored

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

def _pi_audio_device():
    """Pi output for aplay (D52): "sightwise_out" when PipeWire is running, else the jack.

    sightwise_out is a PipeWire output (~/.config/pipewire/pipewire.conf.d/60-sightwise-out.conf on
    the Pi) that copies every sound to the headphone jack (wearer) AND the Bluetooth speaker (panel).
    PipeWire runs inside the desktop login; its socket /run/user/<uid>/pipewire-0 exists only while it
    is up. Without it, aplay would fail on the pipewire device, so we use the jack directly instead.
    """
    runtime = _os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{_os.getuid()}"
    if _Path(runtime, "pipewire-0").exists():
        return "pipewire:NODE=sightwise_out"
    return "plughw:Headphones"


# ALSA output device for aplay. Pi: see _pi_audio_device (D52, supersedes D46's jack-only output).
# Laptop: None = the desktop's default output. Override with the SW_AUDIO_DEVICE environment variable.
AUDIO_DEVICE = _os.environ.get("SW_AUDIO_DEVICE") or (_pi_audio_device() if IS_PI else None)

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

# HC-SR04 (D51): forward, ~7 deg down, at ~1.60 m: guards head/chest height ahead and beeps when
# something is closer than 1.5 m. At 7 deg the lower edge of its +-15 deg cone meets the floor only
# 3.96 m ahead (1.60 / tan 22 deg), past its 4 m limit, so the floor never triggers it.
# "floor" (D47, sensor re-tilted to 42 deg) turns it into the step-down monitor instead.
# sw-reflex reads its own copy of these in reflex/reflex.ini ([sonar] mode, [front]).
SONAR_MODE = "front"
SONAR_TILT_DEG = 7.0
SONAR_HEIGHT_M = 1.60

# Camera frames saved next to sw-reflex's per-sensor CSVs (modules/perception/frame_log.py):
# logs/current/frames/<t_wall>.jpg every FRAME_LOG_INTERVAL_S, plus <t_wall>_beep_<sensor>.jpg per beep.
# On the Pi only (the laptop has no sensor logs to match them with). sw-reflex owns logs/ and deletes
# old runs (reflex.ini [log] keep_runs).
FRAME_LOG_ENABLED = IS_PI
FRAME_LOG_DIR = _Path(__file__).resolve().parent / "logs"
FRAME_LOG_INTERVAL_S = 2.0
FRAME_LOG_WIDTH = 640          # 1280x720 stream -> 640x360 (~30-40 KB per JPEG)
FRAME_LOG_QUALITY = 70
FRAME_LOG_MIN_FREE_MB = 2048   # same floor as reflex.ini [log] min_free_mb

# How long sw-main keeps pinging sw-reflex at start-up before falling back to local audio
# (modules/alerts/sink.py make_sink). Both services start together at boot.
REFLEX_WAIT_S = 20.0 if IS_PI else 0.0

# Speech recognition (hardware/microphone.py): Vosk in grammar mode with the command list from
# core/commands.py. Results whose average word confidence is below VOSK_MIN_CONFIDENCE are dropped
# (grammar mode always returns the closest command, even for noise). Tune from the [MIC] log lines.
VOSK_GRAMMAR = True
VOSK_MIN_CONFIDENCE = 0.60

# Speech-to-text engine: "moonshine" (2026-12-10: Moonshine first, Whisper re-checks what is not a
# command; hardware/moonshine_stt.py), "whisper" (faster-whisper only) or "vosk" (hardware/microphone.py).
# If Moonshine can't load, main.py falls back to Whisper, then to Vosk.
STT_ENGINE = "moonshine"
WHISPER_MODEL = "tiny.en"                 # tested 2026-12-09 on synthesised commands: tiny.en 11/12 clean,
                                          # 10/12 with fan noise; base.en 10/12 and 8/12 at twice the time
WHISPER_MODEL_DIR = _Path(__file__).resolve().parent / "models" / f"faster-whisper-{WHISPER_MODEL}"
# NCNN (YOLO) threads, fixed at model LOAD time. Default would be 4 (all Pi cores) while sw-main may use
# only 3 (CPUAffinity=0-2; core 3 is sw-reflex). Measured on the Pi 2026-12-10, median of 40 frames:
# indoor 194 ms with 3 threads vs 232 ms with 4 (216 with 2); outdoor 290 vs 338 (314).
NCNN_THREADS = 3
WHISPER_THREADS = 2                       # of sw-main's 3 cores; detection keeps running on the third
WHISPER_MAX_NO_SPEECH = 0.6               # drop if every segment is probably not speech
WHISPER_MIN_LOGPROB = -1.0                # drop if the average token log-probability is below this
WHISPER_PROMPT = ("Sight Wise voice commands: what is in front of me, read text, identify currency, "
                  "indoor mode, outdoor mode, standby, sight wise wake up, take me to the hospital. "
                  # Names a Pakistani audience asks the AI about (real-mic test: "Allama Iqbal" came
                  # out as "aloma equal" without them; exact sentences 46 -> 48 of 68 with them).
                  "Questions: who was Allama Iqbal, Quaid-e-Azam, Pakistan, Islamabad.")
WHISPER_MAX_TOKENS = 40                   # cap on decoded tokens per utterance (stuck loops)
# Moonshine (hardware/moonshine_stt.py): STT_ENGINE = "moonshine". Variants in models/moonshine/:
# tiny, tiny-q (int8), base, base-q. Same mic/VAD/filter pipeline as Whisper.
MOONSHINE_DIR = _Path(__file__).resolve().parent / "models" / "moonshine"
MOONSHINE_VARIANT = "tiny"                # real-mic test: tiny + Whisper fallback 45/52 commands, 1.8 s avg
# Voice-activity detection (hardware/whisper_mic.EnergyVAD). end_ms 600: 400 split a sentence in the
# real-mic test, 500 was at the edge; keep the margin for human pauses.
VAD_START_FRAMES = 2
VAD_MIN_MS = 200
VAD_END_MS = 600
# The noise floor never goes below this (int16 RMS). Was 30: in a quiet room (real floor ~10) a short
# "safety off" from the laptop speaker never reached 3 x 30 and was missed 3 times out of 3 live;
# 20 caught it 3/3 and still gave no false start in 6 minutes of recording.
VAD_MIN_FLOOR = 20.0
MOONSHINE_WHISPER_FALLBACK = True        # Moonshine text not actionable -> Whisper re-transcribes the audio
# Moonshine text that is not a command is still used without the Whisper re-check when Moonshine is
# this sure (mean token log-prob). Real-mic test: every output at >= -0.10 was word-perfect (9/9 clear
# questions and background sentences); below that it ranged from fine to garbage. Saves ~4 s per AI question.
MOONSHINE_SURE_LOGPROB = -0.10
MOONSHINE_MIN_LOGPROB = -1.0              # drop if the average token log-probability is below this
MIC_GAIN = 1.0

# Local LLM for general conversation (core/llm.py): llama.cpp's llama-server on the Pi
# (systemd/sw-llm.service) with a small quantized model. Only speech that is not a command goes to it.
LLM_ENABLED = True
LLM_URL = "http://127.0.0.1:8090"
LLM_TIMEOUT_S = 20.0
LLM_MAX_TOKENS = 60                       # about two short sentences

# Latency (2026-12-10): slow camera detection while uncached Piper sentences or the LLM run (speech_gate
# busy flag). Not for Whisper (review: walking warnings were missed). Range-sensor beeps (sw-reflex, own process and core) are never paused.
PAUSE_DETECTION_FOR_SPEECH = True
# Spoken sentences are cached as WAVs (key: voice + speed + text), so a reply heard before plays
# without running Piper again. Common replies are rendered in the background at start-up.
TTS_CACHE_DIR = _Path(__file__).resolve().parent / "data" / "tts_cache"
TTS_CACHE_MAX_FILES = 6000
# Pre-render the fixed replies at start-up? False on the Pi: rendering ~60 sentences there took >10 min
# of CPU and starved detection and Whisper (2026-12-10). Build the cache on the laptop instead:
# python tools/build_tts_cache.py, then rsync data/tts_cache/ to the Pi (same voice = same file names).
TTS_PREWARM = False
# While Whisper / Piper / the LLM work, detection still runs at least this often, so the world model
# never goes stale ("The camera is not giving pictures right now").
PAUSED_DETECTION_INTERVAL_S = 1.0

# Range-sensor beeps at start-up (user, 2026-12-10: start with safety OFF for the detection demo;
# say "safety on" to turn the beeps on). True = beeps on at start-up.
SAFETY_AT_START = False

# Everyday objects (classes.GENERAL: bottle, laptop, phone, ...) are announced on their own too
# (2026-12-10, user): "Bottle ahead." once per object, no distance.
# Everyday objects (bottle, laptop, phone...) are named only when asked ("what is in front of me",
# "is there a bottle"): user, 2026-12-10. True = also announce them on their own (the 9b0b752 behaviour).
GENERAL_AUTO_ANNOUNCE = False
GENERAL_MIN_CONF = 0.55       # a bit stricter than hazards (0.5): this is chat, not safety
GENERAL_REPEAT_S = 60.0       # same class again only after 60 s ...
GENERAL_ABSENT_S = 10.0       # ... and after 10 s out of view
GENERAL_GAP_S = 4.0           # at most one everyday-object announcement every 4 s
GENERAL_TTL_MS = 2000         # dropped if it could not start within 2 s (old news)
# "What is in front of me" / "is there a ...": everything seen in the last few seconds, because
# detection slows to 1 frame/s while Whisper works and tracks have to be re-confirmed afterwards.
DESCRIBE_MEMORY_S = 5.0

# Raw model labels that are never used (2026-12-10): the outdoor model has two speed-breaker labels;
# "speed_breaker" has AP50 0.08 (noise), "Speed Breaker" 0.40 (kept). Both map to one class, so the
# weak one is dropped by its raw label, before tracking.
SILENCED_RAW_LABELS = {"speed_breaker"}
# Self-detection filter (detector.is_self): low-confidence "person" boxes at the bottom of the frame.
SELF_FILTER_MAX_CONF = 0.45

# Currency: below this the picture almost certainly shows no note (black frame 0.08, noise 0.16, real
# notes 0.45-0.60 in the 2026-12-10 test): "I can't see a note clearly, hold it closer."
CURRENCY_MIN_CONF = 0.30
