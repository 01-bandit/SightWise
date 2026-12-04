"""World model + hazard scorer (plan step 3.4).

For every confirmed track: distance (metres), side (left / ahead / right), closing speed, and a
hazard score S in 0..1. An event is emitted when S crosses the alert threshold, at most once per
object per cooldown, with hysteresis so a score wobbling around the threshold doesn't flicker.

Distance comes from camera geometry, not from box size thresholds:

  Ground plane (preferred). The camera sits h = 1.60 m above the floor, tilted θ = 13° down (D33).
  A pixel row y is at angle α = atan((y - cy) / f) below the optical axis, where f = (H/2) / tan(VFOV/2)
  is the focal length in pixels. The floor point seen at row y is at depression θ + α, so
        d = h / tan(θ + α)
  A box's bottom edge is where the object touches the floor, so this gives its distance without
  knowing how big the object is. Check: the bottom image row (α = 20.5°) gives 1.60 / tan(33.5°)
  = 2.42 m, the "ground visible from 2.42 m" number in D33.

  Pinhole size (fallback, when the box bottom is cut by the image edge, i.e. the object is closer
  than 2.42 m). Similar triangles: d = f * real_height / box_height_px.

Range sensors (ToF, HC-SR04) are not used here: they live in the C++ sw-reflex process (D31) and
beep on their own. This module is camera-only.
"""

import math
from dataclasses import dataclass

import config
from modules.perception import classes
from modules.perception.tracker import Track


@dataclass
class HazardEvent:
    track_id: int
    cls: str
    side: str            # "left" / "ahead" / "right"
    distance_m: float | None
    closing_mps: float   # > 0 = getting closer
    score: float
    t: float


class Geometry:
    """Pixel <-> world conversions for one camera setup."""

    def __init__(self, width, height, cam_height_m=None, tilt_deg=None, vfov_deg=None, hfov_deg=None):
        self.W, self.H = width, height
        self.h = cam_height_m if cam_height_m is not None else config.CAMERA_HEIGHT_M
        self.tilt = math.radians(tilt_deg if tilt_deg is not None else config.CAMERA_TILT_DEG)
        vfov = math.radians(vfov_deg if vfov_deg is not None else config.CAMERA_VFOV_DEG)
        hfov = math.radians(hfov_deg if hfov_deg is not None else config.CAMERA_HFOV_DEG)
        self.fy = (height / 2) / math.tan(vfov / 2)   # focal length in pixels, vertical
        self.fx = (width / 2) / math.tan(hfov / 2)    # and horizontal
        self.edge = 0.02 * height                     # a box within 2% of the edge counts as "cut off"

    def ground_distance(self, y_bottom: float) -> float | None:
        """Distance to the floor point seen at pixel row y_bottom; None if at or above the horizon."""
        depression = self.tilt + math.atan((y_bottom - self.H / 2) / self.fy)
        if depression <= math.radians(1.0):           # 1° = ~92 m: treat as "far / horizon"
            return None
        return self.h / math.tan(depression)

    def size_distance(self, box_h_px: float, real_h_m: float) -> float:
        return self.fy * real_h_m / max(box_h_px, 1.0)

    def distance(self, box, ci: classes.ClassInfo) -> float | None:
        x1, y1, x2, y2 = box
        bottom_cut = y2 >= self.H - self.edge
        top_cut = y1 <= self.edge
        if ci.grounded and not bottom_cut:
            return self.ground_distance(y2)
        if ci.real_height_m and not top_cut and not bottom_cut:
            return self.size_distance(y2 - y1, ci.real_height_m)
        if bottom_cut:
            # Closer than the nearest visible floor point: an upper bound is still useful.
            return self.ground_distance(self.H)
        return None

    def side(self, box) -> str:
        """Horizontal angle of the box centre: within ±11° (the middle third of 66°) is "ahead"."""
        cx = (box[0] + box[2]) / 2
        angle = math.degrees(math.atan((cx - self.W / 2) / self.fx))
        if angle < -11:
            return "left"
        if angle > 11:
            return "right"
        return "ahead"


def hazard_score(weight: float, distance_m: float | None, closing_mps: float, side: str) -> float:
    """How urgent is this object right now? Returns 0..1 (alert at >= ALERT_ON, re-arm below ALERT_OFF).

    weight      0..1 from classes.py (stairs, vehicles, potholes = 1.0; bed = 0.4)
    distance_m  metres from the camera, None if unknown (far, or above the horizon)
    closing_mps how fast it gets closer, m/s (walking ≈ 1.2-1.4; > 3 means it is moving towards you)
    side        "left" / "ahead" / "right"
    """
    # TODO(human): combine the four inputs into one score in 0..1.
    raise NotImplementedError


class HazardScorer:
    def __init__(self, geometry: Geometry, score_fn=hazard_score,
                 alert_on=None, alert_off=None, cooldown_s=None):
        self.geo = geometry
        self.score_fn = score_fn       # injectable, so tests can check cooldowns without the real formula
        self.alert_on = alert_on if alert_on is not None else config.HAZARD_ALERT_ON
        self.alert_off = alert_off if alert_off is not None else config.HAZARD_ALERT_OFF
        self.cooldown = cooldown_s if cooldown_s is not None else config.HAZARD_COOLDOWN_S
        self._state = {}               # track id -> {"d": smoothed distance, "t", "v", "armed", "last_alert"}
        self._last_by_kind = {}        # (cls, side) -> time of last alert: survives a tracker ID switch

    def update(self, tracks: list[Track], t: float) -> list[HazardEvent]:
        events = []
        for tr in tracks:
            ci = classes.info(tr.cls)
            if ci.role == classes.IGNORE:
                continue
            d = self.geo.distance(tr.box, ci)
            side = self.geo.side(tr.box)
            st = self._state.setdefault(tr.id, {"d": d, "t": t, "v": 0.0, "armed": True, "last_alert": -1e9})
            closing = self._closing_speed(st, d, t)
            score = self.score_fn(ci.weight, d, closing, side) if ci.role == classes.HAZARD else 0.0

            if score < self.alert_off:
                st["armed"] = True     # hysteresis: only re-arm once clearly below the threshold
            kind = (ci.name, side)
            fire = (ci.role == classes.INFO and st["last_alert"] < 0) or (
                score >= self.alert_on and st["armed"]
                and t - st["last_alert"] >= self.cooldown
                and t - self._last_by_kind.get(kind, -1e9) >= self.cooldown)
            if fire:
                st["armed"] = False
                st["last_alert"] = t
                self._last_by_kind[kind] = t
                events.append(HazardEvent(tr.id, ci.name, side, d, closing, score, t))

        live = {tr.id for tr in tracks}
        for tid in [k for k in self._state if k not in live and t - self._state[k]["t"] > 5.0]:
            del self._state[tid]       # forget tracks gone for > 5 s
        return events

    @staticmethod
    def _closing_speed(st, d, t) -> float:
        """-(dd/dt), smoothed with an exponential moving average because per-frame distance is noisy."""
        if d is None or st["d"] is None or t <= st["t"]:
            st["d"], st["t"] = d, t
            return st["v"]
        raw = -(d - st["d"]) / (t - st["t"])
        st["v"] = 0.7 * st["v"] + 0.3 * raw   # alpha 0.3: ~3 frames (~0.6 s) to follow a change
        st["d"], st["t"] = d, t
        return st["v"]
