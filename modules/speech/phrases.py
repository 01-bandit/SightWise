"""Phrase catalog: every sentence SightWise says on its own has an ID here (plan step 5.1, D5, D10).

What: a dictionary PHRASES = {phrase_id: English text}. Three groups:
  1. Hazard phrases, one per (class x side x distance band), built automatically from the class map
     in modules/perception/classes.py, e.g. "chair_ahead_close" -> "Chair close, ahead."
  2. Floor phrases for the HC-SR04 floor monitor (step down / low obstacle).
  3. System messages (ready, mode switched, goodbye, navigation started/stopped, ...).

Why IDs instead of raw strings: alerts must start playing fast. Each ID is rendered ONCE on the laptop
to a studio-quality clip, data/clips/<id>.wav (tools/generate_clips.py), so at run time the Pi only
plays a file (about 140 ms to first sound) instead of running a TTS engine. The IDs are also what the
C++ sw-reflex receives over IPC ("play clip chair_ahead_close").

How it fits: the perception thread turns a hazard event into an ID with hazard_id(), and the alert
sink (modules/alerts/sink.py) plays data/clips/<id>.wav. Free text (OCR results, navigation, chat)
does not go through the catalog; it is spoken with a live TTS engine instead.

English only for the demo (D5): Vosk understands English only; Urdu clips are future work.
Rule: every phrase is at most 6 words, so an alert is over in about 1.5 s.
"""

from modules.perception import classes

SIDES = ("left", "ahead", "right")
BANDS = ("close", "near")

# Objects closer than this are "close" (urgent wording); further ones are "near".
# 2.0 m is a bit more than one walking second plus the 1.6 m the cane and arm cover.
CLOSE_M = 2.0

# How each side is said out loud.
_SIDE_WORDS = {"left": "on your left", "ahead": "ahead", "right": "on your right"}

# Class names that read badly when we just replace "_" by " ".
_SPOKEN_NAMES = {
    "tv": "TV",
    "smartphone": "phone",
    "charging_adapter": "charger",
    "remote_control": "remote",
}


def spoken_name(cls: str) -> str:
    """Canonical class name -> words to say ("trash_bin" -> "Trash bin")."""
    name = _SPOKEN_NAMES.get(cls, cls.replace("_", " "))
    return name[0].upper() + name[1:]


def band(distance_m) -> str:
    """Distance in metres -> "close" or "near". Unknown distance (None) counts as "near"."""
    if distance_m is not None and distance_m < CLOSE_M:
        return "close"
    return "near"


def hazard_id(cls: str, side: str, distance_m) -> str:
    """The phrase ID for one hazard event, e.g. ("chair", "ahead", 1.2) -> "chair_ahead_close"."""
    return f"{classes.canonical(cls)}_{side}_{band(distance_m)}"


def _hazard_text(cls: str, side: str, band_name: str) -> str:
    # near:  "Chair ahead."          "Chair on your left."
    # close: "Chair close, ahead."   "Chair close, on your left."
    name = spoken_name(cls)
    if band_name == "close":
        return f"{name} close, {_SIDE_WORDS[side]}."
    return f"{name} {_SIDE_WORDS[side]}."


# Floor monitor (HC-SR04 42 deg down, D47). sw-reflex beeps for these itself; the phrases exist so a
# spoken version is available too (e.g. for "what is in front of me").
FLOOR = {
    "floor_drop": "Step down ahead.",
    "floor_obstacle": "Low obstacle ahead.",
}

# System messages. Keep IDs stable: tests and the reflex refer to them.
SYSTEM = {
    "sys_ready": "SightWise is ready.",
    "sys_mode_indoor": "Indoor mode.",
    "sys_mode_outdoor": "Outdoor mode.",
    "sys_goodbye": "Goodbye. Alerts stay on.",
    "sys_nav_started": "Navigation started.",
    "sys_nav_stopped": "Navigation stopped.",
    "sys_sensors_unavailable": "Range sensors unavailable.",
    "sys_camera_unavailable": "Camera unavailable.",
    "sys_nothing_ahead": "Nothing detected in front.",
    "sys_repeat": "Please say that again.",
    "sys_error": "Sorry, something went wrong.",
    "sys_obstacle_front": "Stop. Obstacle in front.",   # fallback range alert (no reflex)
}


def _build() -> dict:
    """Build the full catalog once at import time."""
    phrases = {}
    for cls in classes.CLASSES:              # every canonical class gets all 6 combinations
        for side in SIDES:
            for band_name in BANDS:
                phrases[f"{cls}_{side}_{band_name}"] = _hazard_text(cls, side, band_name)
    phrases.update(FLOOR)
    phrases.update(SYSTEM)
    return phrases


PHRASES = _build()

# Reverse lookup, so a reply string that is exactly a catalog phrase can be played from its clip.
_BY_TEXT = {text: pid for pid, text in PHRASES.items()}


def text(phrase_id: str) -> str:
    """Text of a phrase ID (KeyError for an unknown ID: a typo should fail loudly in tests)."""
    return PHRASES[phrase_id]


def id_for_text(sentence: str):
    """Phrase ID whose text is exactly `sentence`, or None."""
    return _BY_TEXT.get(sentence)
