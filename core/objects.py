"""Questions about one kind of object: "is there a bottle?", "any door?", "where is my phone?" (2026-12-10).

parse_query() turns such a question into a canonical class name (modules/perception/classes.py); the
perception engine answers it from what the camera saw in the last few seconds (PerceptionEngine.find).
The 2026-12-10 test had "is there any water bottle here", "any door", "any window", "any person nearby",
which all ended as "please say that again".
"""
import re

from modules.perception import classes
from modules.speech import phrases

# What people call each class -> canonical name. Built from the class map + common other words.
_EXTRA = {
    "people": "person", "someone": "person", "somebody": "person", "anyone": "person", "anybody": "person",
    "man": "person", "woman": "person", "human": "person", "persons": "person",
    "phone": "smartphone", "mobile": "smartphone", "cell phone": "smartphone", "mobile phone": "smartphone",
    "water bottle": "bottle", "bag": "school_bag", "backpack": "school_bag", "suitcase": "travel_bag",
    "remote": "remote_control", "charger": "charging_adapter", "adapter": "charging_adapter",
    "socket": "power_socket", "switch": "light_switch", "computer": "laptop", "fridge": "refrigerator",
    "staircase": "stairs", "steps": "stairs", "stair": "stairs", "couch": "sofa", "desk": "table",
    "dustbin": "trash_bin", "bin": "trash_bin", "bike": "bicycle", "cycle": "bicycle", "medicine": "medicine_box",
    "tablets": "medicine_strip", "basin": "wash_basin", "sink": "wash_basin", "cars": "car", "chairs": "chair",
    "doors": "door", "bottles": "bottle", "vehicle": "car", "crossing": "zebra_crossing",
    "signal": "traffic_light", "traffic signal": "traffic_light",
}


def _names():
    names = {}
    for cls in classes.CLASSES:
        names[cls.replace("_", " ")] = cls
        names[phrases.spoken_name(cls).lower()] = cls
    names.update(_EXTRA)
    return names


_NAMES = _names()
# Longest names first, so "water bottle" wins over "bottle" and "traffic light" over "light".
_NAME_RE = "|".join(re.escape(n) for n in sorted(_NAMES, key=len, reverse=True))
_QUERY = re.compile(
    r"^(?:(?:is|are) there (?:a |an |any |some )?|any |do you see (?:a |an |any )?|can you see (?:a |an |any )?"
    r"|where is (?:the |my |a )?|where are (?:the |my )?|find (?:the |my |a )?|look for (?:the |my |a )?)"
    r"(?:\w+ ){0,2}?(" + _NAME_RE + r")\b")


def parse_query(text):
    """Canonical class name asked about, or None if this is not such a question."""
    t = text.lower().strip(" .,!?")
    m = _QUERY.search(t)
    return _NAMES[m.group(1)] if m else None
