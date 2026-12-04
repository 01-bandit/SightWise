"""Tests for hazard_score(): the formula that turns one tracked object into an urgency 0..1.

Each case is a situation from the report's worked examples, so a change to the formula that breaks
the documented behaviour fails here.
"""

import pytest

import config
from modules.perception.hazard import hazard_score

ON = config.HAZARD_ALERT_ON          # 0.6


def test_stairs_ahead_at_first_sight_alerts():
    # Floor objects come into view at ~2.4 m; walking at 1.4 m/s they must alert immediately.
    assert hazard_score(1.0, 2.4, 1.4, "ahead") == pytest.approx(0.762, abs=0.01)
    assert hazard_score(1.0, 2.4, 1.4, "ahead") >= ON


def test_person_ahead_alerts_at_about_2_4_m_not_3_m():
    assert hazard_score(0.6, 2.4, 1.4, "ahead") >= ON
    assert hazard_score(0.6, 3.0, 1.4, "ahead") < ON


def test_fast_car_on_the_side_alerts_from_far():
    # 6 m away but closing at 6 m/s: time to contact 1 s.
    assert hazard_score(1.0, 6.0, 6.0, "left") >= ON


def test_still_chair_on_the_side_stays_quiet():
    assert hazard_score(0.6, 1.5, 0.0, "right") < ON


def test_anything_very_close_ahead_alerts():
    # Even the lowest-weight hazard class (0.3) alerts when it is 1 m ahead.
    assert hazard_score(0.3, 1.0, 0.0, "ahead") >= ON


def test_unknown_distance_never_alerts():
    assert hazard_score(1.0, None, 10.0, "ahead") < ON


def test_moving_away_only_proximity_counts():
    # Negative closing speed: time to contact is long, so only "how close" matters.
    assert hazard_score(1.0, 3.0, -2.0, "ahead") == pytest.approx(0.2, abs=0.01)


def test_score_is_bounded():
    for w in (0.0, 0.5, 1.0):
        for d in (0.0, 0.5, 2.0, 10.0, None):
            for v in (-5.0, 0.0, 1.4, 20.0):
                for side in ("left", "ahead", "right"):
                    s = hazard_score(w, d, v, side)
                    assert 0.0 <= s <= 1.0



class _FakeTrack:
    """Just what HazardScorer reads from a track: id, class and box."""
    def __init__(self, tid, cls, box):
        self.id, self.cls, self.box = tid, cls, box


def test_far_jumping_box_does_not_alert():
    """Laptop-run finding: 'person ahead 73.3 m closing +102 m/s' fired on urgency.

    Rows 250/260 of a 720p frame are 14 m / 12.8 m away at 1.60 m, 13 deg: beyond MAX_RANGE_M,
    so they count as 'far', however much the box jumps between frames.
    """
    from modules.perception.hazard import Geometry, HazardScorer
    sc = HazardScorer(Geometry(1280, 720))
    events = []
    for i, y2 in enumerate([250, 260] * 5):
        events += sc.update([_FakeTrack(1, "person", (600, y2 - 60, 640, y2))], t=i * 0.2)
    assert events == []


def test_near_person_walking_towards_alerts():
    """Control for the test above: the same person coming from 4 m to 2 m does alert."""
    from modules.perception.hazard import Geometry, HazardScorer
    geo = Geometry(1280, 720)
    sc = HazardScorer(geo)
    events = []
    # find the row for each distance by inverting d = h / tan(tilt + atan((y - H/2) / fy))
    import math
    for i in range(15):
        d = 4.0 - 0.14 * i * 1.0                     # 1.4 m/s at 10 frames/s
        y2 = geo.H / 2 + geo.fy * math.tan(math.atan(geo.h / d) - geo.tilt)
        events += sc.update([_FakeTrack(1, "person", (600, y2 - 200, 680, y2))], t=i * 0.1)
    assert len(events) == 1 and events[0].cls == "person"
