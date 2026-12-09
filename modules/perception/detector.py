"""Detector wrapper (plan step 3.2): one interface for the indoor and outdoor YOLO models.

The model itself is still loaded and swapped by core/model_manager.py (only one model in RAM at a
time). This wrapper turns an Ultralytics result into plain Detection objects with canonical class
names, so nothing downstream depends on Ultralytics.
"""

from dataclasses import dataclass

import config
from modules.perception import classes


@dataclass
class Detection:
    cls: str                                  # canonical class name (classes.py)
    conf: float                               # detector confidence 0..1
    box: tuple[float, float, float, float]    # x1, y1, x2, y2 in frame pixels
    raw: str = ""                             # the model's own label ("Speed Breaker" vs "speed_breaker")


class Detector:
    def __init__(self, model, conf: float = 0.30):
        # conf 0.30 sits between the old indoor (0.35) and outdoor (0.25) thresholds; the tracker's
        # min_hits filter removes one-frame false positives, so we can afford a lower threshold.
        self.model = model
        self.conf = conf

    def detect(self, frame) -> list[Detection]:
        """Run the model on one BGR frame and return every box with a known or unknown class."""
        result = self.model(frame, conf=self.conf, verbose=False)[0]
        if result.boxes is None or len(result.boxes) == 0:
            return []
        # One .cpu().numpy() per tensor instead of per box: fewer Python<->torch round trips.
        xyxy = result.boxes.xyxy.cpu().numpy()
        cls_ids = result.boxes.cls.cpu().numpy().astype(int)
        confs = result.boxes.conf.cpu().numpy()
        return [
            Detection(classes.canonical(result.names[c]), float(p), tuple(map(float, b)), result.names[c])
            for b, c, p in zip(xyxy, cls_ids, confs)
        ]


def is_self(det, frame_h) -> bool:
    """A low-confidence "person" box at the bottom of the frame: the wearer's own hands, lap or blanket.

    Rule (tuned on 3,085 logged frames, 2026-12-10): class person, box touches the bottom edge, its top
    is in the lower half, and confidence < SELF_FILTER_MAX_CONF (0.45). Without the confidence cap the
    rule removed mostly REAL people (camera tilted up: faces sit low in the frame).
    """
    x1, y1, x2, y2 = det.box
    return (det.cls == "person" and y2 >= 0.98 * frame_h and y1 > 0.5 * frame_h
            and det.conf < config.SELF_FILTER_MAX_CONF)


def keep(dets, frame_h):
    """Drop silenced raw labels (config.SILENCED_RAW_LABELS) and the wearer's own body."""
    return [d for d in dets if d.raw not in config.SILENCED_RAW_LABELS and not is_self(d, frame_h)]
