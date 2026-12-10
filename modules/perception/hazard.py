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

Range sensors: they live in the C++ sw-reflex process (D31) and beep on their own. Since
2026-12-09 the scorer also reads the front HC-SR04's latest distance (front_m_fn, fed by the
reflex's range events): for an object AHEAD whose camera distance is unknown, or further than the
sensor says, the sensor's real measurement is used. Nothing is called "close" from guesswork.

Repeats (2026-12-10): a (class, side) is announced once and then stays quiet for as long as it stays
in view. It is said again only if it really got closer (track-median distance dropped by
HAZARD_REPEAT_CLOSER_M, 0.7 m, or it approaches faster than HAZARD_REPEAT_CLOSING_MPS), or if it was
out of view for HAZARD_ABSENT_RESET_S (10 s) and comes back - and never twice within
HAZARD_MIN_REPEAT_S (60 s), except once when it becomes close (< phrases.CLOSE_M, 2 m) after a warning
given while it was further away. A person standing in front of you is said once, and a tracker ID
switch can't restart it. Detections below HAZARD_MIN_CONF never raise an alert.
"""

import math
from dataclasses import dataclass

import config
from modules.perception import classes
from modules.speech.phrases import CLOSE_M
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
        # Cut by the bottom edge: the camera can't tell how far it is. This used to return the nearest
        # visible floor distance as an "upper bound" (1.55 m with the side-mounted camera), which made
        # every object touching the bottom of the frame "close" - your own hands, a table edge, a chair
        # (seen 2026-12-09: 14 of 14 indoor alerts were "... 1.5 m"). Unknown is now unknown; the
        # scorer asks the front ultrasonic sensor instead (front_m_fn).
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

    The score is   S = harm(weight) x risk(distance, closing speed) x direction(side)

    1. risk = max(proximity, urgency), both 0..1:
       - proximity: how close it is, whatever it does.  1 at <= 1.0 m, falling linearly to 0 at 3.5 m.
             proximity = clamp((3.5 - d) / 2.5)
       - urgency: how soon we would reach it.  Time to contact tau = d / v, where v is the closing
         speed but at least 0.3 m/s (so a still object in front of a still user is not "never").
         1 at tau <= 1 s, falling linearly to 0 at tau = 4 s.
             urgency = clamp((4 - tau) / 3)
         Taking the max means a near object is risky even if nobody moves (proximity), and a far
         object is risky if it approaches fast, like a car (urgency).
    2. harm = 0.5 + 0.5 x weight: maps the class weight 0..1 to 0.5..1. Using the weight directly
       would make a person (0.6) too quiet to ever alert; this way the weight ranks classes but a
       very close object of any hazard class can still reach the threshold.
    3. direction = 1.0 straight ahead, 0.65 on the sides: we walk into what is ahead; side objects
       are passed by (and the hinge ToF sensors guard the sides at head height).

    Unknown distance (far, or above the horizon) gets risk 0.2, which can never reach 0.6 alone.

    Worked examples (walking at 1.4 m/s, ALERT_ON = 0.6):
      stairs ahead, 2.4 m: tau = 1.71 s -> urgency 0.76 -> S = 1.0 x 0.76 x 1.0 = 0.76  (alert)
      person ahead, 2.4 m: same risk 0.76 x harm 0.8 = 0.61 (alert, ~1.7 s before contact)
      person ahead, 3.0 m: tau = 2.14 s -> urgency 0.62 -> S = 0.50 (not yet)
      car on the left, 6 m, closing 6 m/s: tau = 1 s -> urgency 1 -> S = 1.0 x 1.0 x 0.65 = 0.65 (alert)
      chair on the right, 1.5 m, standing still: proximity 0.8 -> S = 0.8 x 0.8 x 0.65 = 0.42 (quiet)
    """
    if distance_m is None:
        risk = 0.2
    else:
        d = max(distance_m, 0.0)
        proximity = _clamp01((3.5 - d) / 2.5)
        tau = d / max(closing_mps, 0.3)          # seconds until contact at the current closing speed
        urgency = _clamp01((4.0 - tau) / 3.0)
        risk = max(proximity, urgency)
    harm = 0.5 + 0.5 * weight
    direction = 1.0 if side == "ahead" else 0.65
    return _clamp01(harm * risk * direction)


def _clamp01(x: float) -> float:
    """Limit x to the range 0..1."""
    return min(max(x, 0.0), 1.0)


# Beyond this the ground-plane distance is unreliable (at 10 m one pixel row is ~0.3 m), so treat
# the object as "far" (distance unknown). Closing speeds are capped for the same reason: a car at
# 50 km/h closes at ~14 m/s, so anything faster is a measurement glitch.
MAX_RANGE_M = 10.0
MAX_CLOSING_MPS = 15.0


class HazardScorer:
    def __init__(self, geometry: Geometry, score_fn=hazard_score,
                 alert_on=None, alert_off=None, cooldown_s=None, front_m_fn=None,
                 absent_s=None, repeat_closer_m=None, repeat_closing_mps=None, min_conf=None,
                 min_repeat_s=None):
        self.geo = geometry
        self.front_m_fn = front_m_fn   # () -> latest front ultrasonic distance in m, or None if stale
        self.absent_s = config.HAZARD_ABSENT_RESET_S if absent_s is None else absent_s
        self.min_repeat_s = config.HAZARD_MIN_REPEAT_S if min_repeat_s is None else min_repeat_s
        self._seen_kind = {}           # (cls, side) -> last time a confident track of it was seen
        self.repeat_closer_m = config.HAZARD_REPEAT_CLOSER_M if repeat_closer_m is None else repeat_closer_m
        self.repeat_closing = config.HAZARD_REPEAT_CLOSING_MPS if repeat_closing_mps is None else repeat_closing_mps
        self.min_conf = config.HAZARD_MIN_CONF if min_conf is None else min_conf
        self.score_fn = score_fn       # injectable, so tests can check cooldowns without the real formula
        self.alert_on = alert_on if alert_on is not None else config.HAZARD_ALERT_ON
        self.alert_off = alert_off if alert_off is not None else config.HAZARD_ALERT_OFF
        self.cooldown = cooldown_s if cooldown_s is not None else config.HAZARD_COOLDOWN_S
        self._state = {}               # track id -> {"d": smoothed distance, "t", "v", "armed", "last_alert"}
        self._last_by_kind = {}        # (cls, side) -> (time, distance) of last alert: survives an ID switch
        self._last_general = -1e9      # time of the last everyday-object announcement (GENERAL_GAP_S)
        self._back = {}                # kind -> True: was out of view long enough, not re-announced yet

    def update(self, tracks: list[Track], t: float) -> list[HazardEvent]:
        events = []
        for tr in tracks:
            ci = classes.info(tr.cls)
            if ci.role == classes.IGNORE:
                continue
            need = min(self.min_conf, config.HAZARD_MIN_CONF_CRITICAL) \
                if ci.name in config.SAFETY_CRITICAL else self.min_conf
            if getattr(tr, "conf", 1.0) < need:
                continue               # an unsure detection is never worth interrupting the user for
            if ci.role == classes.GENERAL:
                if not config.GENERAL_AUTO_ANNOUNCE:
                    continue           # everyday objects: only when asked (describe / find)
                ev = self._general(tr, ci, t)
                if ev is not None:
                    events.append(ev)
                continue
            d = self.geo.distance(tr.box, ci)
            if d is not None and d > MAX_RANGE_M:
                d = None               # near the horizon one pixel is metres: too noisy to use
            side = self.geo.side(tr.box)
            if side == "ahead" and self.front_m_fn is not None:
                front = self.front_m_fn()
                # The ultrasonic looks straight ahead: a real distance beats an unknown or a longer
                # camera estimate (it measures the nearest thing in front, which is what you'd walk into).
                # Only when the camera has no distance at all: the ultrasonic measures the nearest
                # thing ahead (desk, hand, wall), which is often NOT the detected object. Replacing
                # a camera estimate with it made a person 3 m away "close" and its jumps looked like
                # approaches (2026-12-10: "Person close, ahead" 9 times in 6 minutes).
                if front is not None and d is None:
                    d = front
            st = self._state.setdefault(tr.id, {"d": d, "t": t, "v": 0.0, "armed": True, "last_alert": -1e9,
                                                "hist": []})
            closing = self._closing_speed(st, d, t)
            # "Got closer" is judged on the median of the track's last 5 distances: single camera
            # estimates of a person sitting still jumped 0.5-1.2 m and looked like approaches.
            if d is not None:
                st["hist"] = (st["hist"] + [d])[-5:]
            d_med = sorted(st["hist"])[len(st["hist"]) // 2] if st["hist"] else None
            score = self.score_fn(ci.weight, d, closing, side) if ci.role == classes.HAZARD else 0.0

            if score < self.alert_off:
                st["armed"] = True     # hysteresis: only re-arm once clearly below the threshold
            kind = (ci.name, side)
            last_t, last_d = self._last_by_kind.get(kind, (-1e9, None))
            prev_seen = self._seen_kind.get(kind, -1e9)
            self._seen_kind[kind] = t
            # News = never announced, back after being out of view, or it really got closer.
            got_closer = (d_med is not None and last_d is not None and last_d - d_med >= self.repeat_closer_m) \
                or closing >= self.repeat_closing
            if t - prev_seen >= self.absent_s:
                self._back[kind] = True    # sticky until announced: one blocked frame must not lose it
            came_back = self._back.get(kind, False)
            # Never the same (class, side) twice within min_repeat_s ...
            kind_ok = last_t < -1e8 or (t - last_t >= self.min_repeat_s and (came_back or got_closer))
            # ... except once when it is now CLOSE and was not at the last warning (review 2026-12-10:
            # walking up to a chair gave "Chair ahead." at 1.7 m and then silence).
            escalate = (last_t > -1e8 and d_med is not None and d_med < CLOSE_M
                        and (last_d is None or last_d >= CLOSE_M) and t - last_t >= self.cooldown)
            # INFO classes and ANNOUNCE_ON_SIGHT hazards (stairs): once per track as soon as seen, whatever
            # the distance, and (like hazards) once per repeat window per (class, side). Stairs boxes almost
            # always run off the bottom of the picture (no camera distance), and the ultrasonic only sees
            # stairs that rise in front at chest/head height, not stairs going down (2026-12-10).
            on_sight = ci.role == classes.INFO or ci.name in config.ANNOUNCE_ON_SIGHT
            fire = (on_sight and st["last_alert"] < 0 and kind_ok) or (
                score >= self.alert_on and (st["armed"] or got_closer or escalate)   # closer = news, even
                and t - st["last_alert"] >= self.cooldown                 # if the score never dipped
                and (kind_ok or escalate))
            if fire:
                st["armed"] = False
                st["last_alert"] = t
                self._last_by_kind[kind] = (t, d_med)
                self._back.pop(kind, None)
                events.append(HazardEvent(tr.id, ci.name, side, d, closing, score, t))

        live = {tr.id for tr in tracks}
        for tid in [k for k in self._state if k not in live and t - self._state[k]["t"] > 5.0]:
            del self._state[tid]       # forget tracks gone for > 5 s
        return events

    def _general(self, tr, ci, t):
        """Everyday objects (role GENERAL): "Bottle ahead." once, without being asked.

        Once per track; the same class (any side) again only after GENERAL_REPEAT_S and after it was out
        of view for GENERAL_ABSENT_S; and at most one general announcement per GENERAL_GAP_S overall, so
        a desk full of things is not read out in one breath. No distance: it is information, not a warning.
        """
        st = self._state.setdefault(tr.id, {"d": None, "t": t, "v": 0.0, "armed": True, "last_alert": -1e9,
                                            "hist": []})
        st["t"] = t
        kind = (ci.name, "any")
        last_t, _ = self._last_by_kind.get(kind, (-1e9, None))
        prev_seen = self._seen_kind.get(kind, -1e9)
        self._seen_kind[kind] = t
        if st["last_alert"] > 0 or getattr(tr, "conf", 1.0) < config.GENERAL_MIN_CONF:
            return None
        if t - prev_seen >= config.GENERAL_ABSENT_S:
            self._back[kind] = True
        news = last_t < -1e8 or (t - last_t >= config.GENERAL_REPEAT_S and self._back.get(kind, False))
        if not news or t - self._last_general < config.GENERAL_GAP_S:
            return None
        st["last_alert"] = t
        self._last_general = t
        self._last_by_kind[kind] = (t, None)
        self._back.pop(kind, None)
        return HazardEvent(tr.id, ci.name, self.geo.side(tr.box), None, 0.0, 0.0, t)

    @staticmethod
    def _closing_speed(st, d, t) -> float:
        """-(dd/dt), smoothed with an exponential moving average because per-frame distance is noisy."""
        if d is None or st["d"] is None or t <= st["t"]:
            st["d"], st["t"] = d, t
            return st["v"]
        raw = -(d - st["d"]) / (t - st["t"])
        raw = min(max(raw, -MAX_CLOSING_MPS), MAX_CLOSING_MPS)   # one bad box must not mean "100 m/s"
        st["v"] = 0.7 * st["v"] + 0.3 * raw   # alpha 0.3: ~3 frames (~0.6 s) to follow a change
        st["d"], st["t"] = d, t
        return st["v"]
