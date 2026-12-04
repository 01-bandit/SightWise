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
