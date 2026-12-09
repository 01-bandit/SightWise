"""Step 3.2: every label of both models maps to one known class; duplicates merge."""
from pathlib import Path

import yaml

from modules.perception import classes

ROOT = Path(__file__).resolve().parents[2]
META = {
    "indoor": ROOT / "models/indoor/exports/indoor_v2a_416_fp16_ncnn_model/metadata.yaml",
    "outdoor": ROOT / "models/outdoor/exports/outdoor_512_fp32_ncnn_model/metadata.yaml",
}


def test_duplicates_merge():
    assert classes.canonical("Car") == classes.canonical("car") == "car"
    assert classes.canonical("Speed Breaker") == classes.canonical("speed_breaker") == "speed_breaker"
    assert classes.canonical("Poles") == "pole"
    assert classes.canonical("Traffic Lights") == "traffic_light"


def test_every_model_label_is_known():
    for name, path in META.items():
        if not path.exists():      # weights are gitignored: skip on a fresh clone
            continue
        labels = yaml.safe_load(path.read_text())["names"].values()
        unknown = [l for l in labels if classes.canonical(l) not in classes.CLASSES]
        assert not unknown, f"{name} labels missing from classes.py: {unknown}"


def test_unknown_label_is_ignored_not_crash():
    ci = classes.info("hoverboard")
    assert ci.role == classes.IGNORE


def test_d2_proactive_classes():
    for c in ["stairs", "door", "person", "chair", "car", "pole", "pothole", "speed_breaker"]:
        assert classes.CLASSES[c].role == classes.HAZARD
    for c in ["zebra_crossing", "traffic_light"]:
        assert classes.CLASSES[c].role == classes.INFO
    assert classes.CLASSES["smartphone"].role == classes.GENERAL    # announced, never as a warning
    assert classes.CLASSES["window"].role == classes.IGNORE         # only when asked
