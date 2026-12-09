"""One class map for both YOLO models (plan step 3.2, decision D2).

The indoor model (27 classes) and the outdoor model (18 classes) were trained on different
datasets, so the outdoor one has duplicates ("Car" and "car", "Speed Breaker" and
"speed_breaker") and inconsistent spelling ("Poles", "Traffic Lights"). Everything after the
detector works on the canonical names below, so the tracker never sees "Car" and "car" as two
different objects and the phrase list has one entry per thing.
"""

from dataclasses import dataclass

# Roles decide what the hazard scorer does with a class (D2):
HAZARD = "hazard"   # announced proactively while walking
INFO = "info"       # announced proactively, but never as a warning (zebra crossing, traffic light)
GENERAL = "general" # everyday objects (bottle, laptop, ...): announced once on their own, no warning
                     # wording, no distance, at most one every few seconds (2026-12-10, user request)
IGNORE = "ignore"   # only when the user asks: fixed to the wall (window, switch, socket) and classes the
                     # model can't detect reliably (medicine box/strip, travel bag: AP50 0.00-0.16)
# Handheld / table-top classes have grounded=False (2026-12-10): their box bottom is a hand or a table,
# not the floor, so the ground-plane distance is nonsense (a phone held at 0.5 m was said as 6.5 m).
# With no real height either, they get no distance at all: better none than a wrong one.


@dataclass(frozen=True)
class ClassInfo:
    name: str              # canonical name, used by the tracker, scorer and phrase list
    role: str              # HAZARD / INFO / IGNORE
    weight: float          # 0..1, how much harm a collision does (D2's harm + body-scale tests)
    real_height_m: float | None  # typical height, for the size-based distance estimate; None = too variable
    grounded: bool = True  # box bottom touches the floor, so the ground-plane distance is valid


# Canonical classes. Heights are typical adult-world sizes (furniture standards, vehicle specs);
# they only matter when the box bottom is cut off by the image edge, see hazard.py.
CLASSES = {c.name: c for c in [
    # --- both models ---
    ClassInfo("person", HAZARD, 0.6, 1.70),
    ClassInfo("door", HAZARD, 0.5, 2.00),
    # --- indoor ---
    ClassInfo("stairs", HAZARD, 1.0, None),          # height varies with the number of steps
    ClassInfo("chair", HAZARD, 0.6, 0.90),
    ClassInfo("table", HAZARD, 0.6, 0.75),
    ClassInfo("stool", HAZARD, 0.7, 0.45),           # low: the cane finds it, the eyes-level sensors don't
    ClassInfo("sofa", HAZARD, 0.5, 0.85),
    ClassInfo("bed", HAZARD, 0.4, 0.60),
    ClassInfo("cupboard", HAZARD, 0.5, 1.80),
    ClassInfo("wardrobe", HAZARD, 0.5, 1.90),
    ClassInfo("refrigerator", HAZARD, 0.4, 1.70),
    ClassInfo("water_dispenser", HAZARD, 0.4, 1.00),
    ClassInfo("toilet", HAZARD, 0.3, 0.75),
    ClassInfo("wash_basin", HAZARD, 0.3, 0.85),
    ClassInfo("window", IGNORE, 0.0, None, grounded=False),
    ClassInfo("medicine_box", IGNORE, 0.0, None, grounded=False),
    ClassInfo("medicine_strip", IGNORE, 0.0, None, grounded=False),
    ClassInfo("light_switch", IGNORE, 0.0, None, grounded=False),
    ClassInfo("bottle", GENERAL, 0.0, None, grounded=False),
    ClassInfo("travel_bag", IGNORE, 0.0, None, grounded=False),
    ClassInfo("knife", GENERAL, 0.0, None, grounded=False),
    ClassInfo("remote_control", GENERAL, 0.0, None, grounded=False),
    ClassInfo("power_socket", IGNORE, 0.0, None, grounded=False),
    ClassInfo("smartphone", GENERAL, 0.0, None, grounded=False),
    ClassInfo("laptop", GENERAL, 0.0, None, grounded=False),
    ClassInfo("school_bag", GENERAL, 0.0, None, grounded=False),
    ClassInfo("charging_adapter", GENERAL, 0.0, None, grounded=False),
    # --- outdoor ---
    ClassInfo("car", HAZARD, 1.0, 1.50),
    ClassInfo("bus", HAZARD, 1.0, 3.00),
    ClassInfo("truck", HAZARD, 1.0, 3.20),
    ClassInfo("motorcycle", HAZARD, 1.0, 1.10),
    ClassInfo("bicycle", HAZARD, 0.8, 1.00),
    ClassInfo("pole", HAZARD, 0.8, None),            # top usually out of frame
    ClassInfo("pothole", HAZARD, 1.0, None),         # flat on the ground: ground plane only
    ClassInfo("speed_breaker", HAZARD, 0.7, None),
    ClassInfo("fence", HAZARD, 0.6, 1.20),
    ClassInfo("tree", HAZARD, 0.6, None),
    ClassInfo("trash_bin", HAZARD, 0.5, 1.00),
    ClassInfo("bench", HAZARD, 0.5, 0.80),
    ClassInfo("zebra_crossing", INFO, 0.0, None),
    ClassInfo("traffic_light", INFO, 0.0, None, grounded=False),  # hangs above the road
]}

# Raw model labels that are not already canonical. Anything not listed here is lower-cased and
# spaces become underscores, which covers every indoor label as-is.
_ALIASES = {
    "Car": "car",
    "Poles": "pole",
    "Speed Breaker": "speed_breaker",
    "Traffic Lights": "traffic_light",
}


def canonical(raw_label: str) -> str:
    """Turn a model label into the canonical class name ("Speed Breaker" -> "speed_breaker")."""
    if raw_label in _ALIASES:
        return _ALIASES[raw_label]
    return raw_label.strip().lower().replace(" ", "_")


def info(raw_or_canonical: str) -> ClassInfo:
    """ClassInfo for a label. Unknown labels are IGNORE, so a retrained model can't crash the loop."""
    name = canonical(raw_or_canonical)
    return CLASSES.get(name, ClassInfo(name, IGNORE, 0.0, None))
