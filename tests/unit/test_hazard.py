"""Step 3.4: distance geometry, side, cooldown and hysteresis (with a stub score function)."""
import math

import pytest

from modules.perception import classes
from modules.perception.detector import Detection
from modules.perception.hazard import Geometry, HazardScorer
from modules.perception.tracker import Tracker

W, H = 1280, 720


@pytest.fixture
def geo():
    return Geometry(W, H, cam_height_m=1.60, tilt_deg=13.0, vfov_deg=41.0, hfov_deg=66.0)


def test_bottom_row_is_2_42_m(geo):
    # D33: with a 13° tilt the ground is visible from 2.42 m
    assert geo.ground_distance(H) == pytest.approx(2.42, abs=0.01)


def test_centre_row_is_h_over_tan_tilt(geo):
    assert geo.ground_distance(H / 2) == pytest.approx(1.60 / math.tan(math.radians(13)), rel=1e-6)


def test_above_horizon_is_none(geo):
    assert geo.ground_distance(0) is None


def test_size_fallback_when_bottom_cut(geo):
    ci = classes.CLASSES["person"]
    # box touches the bottom edge -> upper bound = nearest visible floor point
    assert geo.distance((600, 100, 700, H), ci) == pytest.approx(2.42, abs=0.01)
    # hanging traffic light (not grounded), fully visible, no height -> unknown
    assert geo.distance((600, 100, 650, 200), classes.CLASSES["traffic_light"]) is None


def test_side(geo):
    assert geo.side((0, 0, 100, 100)) == "left"
    assert geo.side((590, 0, 690, 100)) == "ahead"
    assert geo.side((1180, 0, 1280, 100)) == "right"


def feed(scorer, tracker, n, box, cls="chair", t0=0.0, dt=0.2):
    events = []
    for i in range(n):
        t = t0 + i * dt
        events += scorer.update(tracker.update([Detection(cls, 0.9, box)], t), t)
    return events


def test_one_alert_per_cooldown(geo):
    s = HazardScorer(geo, score_fn=lambda *a: 0.9, alert_on=0.6, alert_off=0.4, cooldown_s=8.0)
    tr = Tracker()
    ev = feed(s, tr, 30, (600, 300, 700, 600))        # 6 s of a constant hazard
    assert len(ev) == 1


def test_hysteresis_rearm_needs_score_below_off(geo):
    scores = iter([0.9, 0.9, 0.55, 0.55, 0.9, 0.3, 0.9])   # one per confirmed frame
    s = HazardScorer(geo, score_fn=lambda *a: next(scores), alert_on=0.6, alert_off=0.4, cooldown_s=0.0)
    tr = Tracker()
    ev = feed(s, tr, 8, (600, 300, 700, 600))
    # fires on the first 0.9; 0.55 doesn't re-arm, so the next 0.9 is silent; 0.3 re-arms; last 0.9 fires
    assert len(ev) == 2


def test_ignored_classes_never_alert(geo):
    s = HazardScorer(geo, score_fn=lambda *a: 1.0)
    assert feed(s, Tracker(), 10, (600, 300, 700, 600), cls="smartphone") == []


def test_info_class_announced_once(geo):
    s = HazardScorer(geo, score_fn=lambda *a: 0.0)
    ev = feed(s, Tracker(), 10, (400, 500, 900, 700), cls="zebra_crossing")
    assert len(ev) == 1
