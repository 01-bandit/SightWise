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


def test_bottom_cut_box_has_unknown_distance(geo):
    ci = classes.CLASSES["person"]
    # box touches the bottom edge -> the camera can't tell: unknown (no fake "nearest floor" distance)
    assert geo.distance((600, 100, 700, H), ci) is None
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
    s = HazardScorer(geo, score_fn=lambda *a: next(scores), alert_on=0.6, alert_off=0.4, cooldown_s=0.0,
                     absent_s=0.0, min_repeat_s=0.0)
    tr = Tracker()
    ev = feed(s, tr, 8, (600, 300, 700, 600))
    # fires on the first 0.9; 0.55 doesn't re-arm, so the next 0.9 is silent; 0.3 re-arms; last 0.9 fires
    assert len(ev) == 2


def test_ignored_classes_never_alert(geo):
    s = HazardScorer(geo, score_fn=lambda *a: 1.0)
    assert feed(s, Tracker(), 10, (600, 300, 700, 600), cls="window") == []


def test_everyday_object_announced_once_without_distance(geo, monkeypatch):
    import config
    monkeypatch.setattr(config, "GENERAL_AUTO_ANNOUNCE", True)       # off by default since 2026-12-10
    s = HazardScorer(geo, score_fn=lambda *a: 1.0)
    ev = feed(s, Tracker(), 300, (600, 300, 700, 600), cls="bottle")     # 60 s in view
    assert len(ev) == 1 and ev[0].distance_m is None and ev[0].score == 0.0


def test_info_class_announced_once(geo):
    s = HazardScorer(geo, score_fn=lambda *a: 0.0)
    ev = feed(s, Tracker(), 10, (400, 500, 900, 700), cls="zebra_crossing")
    assert len(ev) == 1


# ---- 2026-12-09: front sensor distance, no repeats for things that don't get closer, min confidence

def feed_conf(scorer, tracker, n, box, conf, cls="person", t0=0.0, dt=0.2):
    events = []
    for i in range(n):
        t = t0 + i * dt
        events += scorer.update(tracker.update([Detection(cls, conf, box)], t), t)
    return events


def test_bottom_cut_person_is_quiet_without_the_front_sensor(geo):
    s = HazardScorer(geo)                                     # real score function
    assert feed(s, Tracker(), 20, (560, 200, 720, H), cls="person") == []


def test_front_sensor_gives_the_real_distance_ahead(geo):
    s = HazardScorer(geo, front_m_fn=lambda: 0.9)             # ultrasonic: something at 0.9 m
    ev = feed(s, Tracker(), 10, (560, 200, 720, H), cls="person")
    assert len(ev) == 1 and ev[0].distance_m == pytest.approx(0.9)


def test_front_sensor_is_not_used_for_side_objects(geo):
    s = HazardScorer(geo, front_m_fn=lambda: 0.9)
    assert feed(s, Tracker(), 10, (0, 200, 150, H), cls="person") == []


def test_still_object_is_announced_once_while_in_view(geo):
    s = HazardScorer(geo, score_fn=lambda *a: 0.9, cooldown_s=8.0)
    ev = feed(s, Tracker(), 600, (600, 300, 700, 600))         # 2 minutes, standing still
    assert len(ev) == 1


def test_announced_again_after_5_s_out_of_view(geo):
    s = HazardScorer(geo, score_fn=lambda *a: 0.9, cooldown_s=8.0)
    ev = feed(s, Tracker(), 20, (600, 300, 700, 600))                  # 0-4 s in view
    ev += feed(s, Tracker(), 20, (600, 300, 700, 600), t0=6.0)         # gone 2 s: same object
    assert len(ev) == 1
    ev += feed(s, Tracker(), 20, (600, 300, 700, 600), t0=17.0)        # gone 13 s, but < 60 s since
    assert len(ev) == 1                                                # the last announcement: quiet
    ev += feed(s, Tracker(), 20, (600, 300, 700, 600), t0=70.0)        # gone again, 70 s later: news
    assert len(ev) == 2


def test_tracker_id_switch_does_not_restart_the_announcement(geo):
    s = HazardScorer(geo, score_fn=lambda *a: 0.9, cooldown_s=8.0)
    ev = feed(s, Tracker(), 10, (600, 300, 700, 600))
    ev += feed(s, Tracker(), 60, (600, 300, 700, 600), t0=2.0)    # new tracker = new IDs, same chair, still in view
    assert len(ev) == 1


def test_repeats_when_it_really_gets_closer_but_not_within_60_s(geo):
    dist = iter([3.0] * 5 + [2.0] * 400)
    s = HazardScorer(geo, score_fn=lambda *a: 0.9, cooldown_s=8.0,
                     front_m_fn=lambda: next(dist))
    # bottom-cut box: the camera has no distance, so the ultrasonic's is used (3.0 m, then 2.0 m)
    ev = feed(s, Tracker(), 355, (600, 300, 700, H))
    assert len(ev) == 2 and ev[1].t - ev[0].t >= 60.0


def test_front_sensor_does_not_override_a_camera_distance(geo):
    s = HazardScorer(geo, score_fn=lambda *a: 0.9, front_m_fn=lambda: 0.4)
    ev = feed(s, Tracker(), 10, (600, 300, 700, 600))           # camera: ~3.1 m on the floor
    assert len(ev) == 1 and ev[0].distance_m > 2.5


def test_low_confidence_detections_never_alert(geo):
    s = HazardScorer(geo, score_fn=lambda *a: 1.0, min_conf=0.5)
    assert feed_conf(s, Tracker(), 20, (600, 300, 700, 600), conf=0.35) == []    # person: critical, 0.40
    assert feed_conf(s, Tracker(), 20, (600, 300, 700, 600), conf=0.45, cls="chair") == []   # 0.50
    assert len(feed_conf(s, Tracker(), 20, (600, 300, 700, 600), conf=0.6)) == 1


def test_stairs_announced_on_sight_with_side_even_without_distance():
    from modules.perception.hazard import Geometry, HazardScorer
    from modules.perception.tracker import Tracker
    from modules.perception.detector import Detection
    geo = Geometry(1280, 720)
    s = HazardScorer(geo, front_m_fn=lambda: None)       # no ultrasonic echo
    tr, ev = Tracker(), []
    for k in range(30):                                   # 6 s, box cut by the bottom edge, on the left
        ev += s.update(tr.update([Detection("stairs", 0.8, (50, 300, 400, 720))], k * 0.2), k * 0.2)
    assert [(e.cls, e.side, e.distance_m) for e in ev] == [("stairs", "left", None)]
    # a chair in the same situation stays quiet (no distance, score 0.2): only stairs are on-sight
    s2, tr2, ev2 = HazardScorer(geo, front_m_fn=lambda: None), Tracker(), []
    for k in range(30):
        ev2 += s2.update(tr2.update([Detection("chair", 0.8, (50, 300, 400, 720))], k * 0.2), k * 0.2)
    assert ev2 == []


def test_safety_critical_classes_warn_from_040_others_from_050():
    from modules.perception.hazard import Geometry, HazardScorer
    from modules.perception.tracker import Tracker
    from modules.perception.detector import Detection
    geo = Geometry(1280, 720)

    def run(cls):
        s, tr, ev = HazardScorer(geo, score_fn=lambda *a: 0.9, front_m_fn=lambda: 1.2), Tracker(), []
        for k in range(10):
            ev += s.update(tr.update([Detection(cls, 0.45, (560, 300, 720, 720))], k * 0.2), k * 0.2)
        return ev
    assert len(run("car")) == 1 and len(run("stairs")) == 1     # critical: 0.45 >= 0.40
    assert run("chair") == []                                   # not critical: needs 0.50


def test_everyday_objects_only_when_asked(monkeypatch):
    import config
    from modules.perception.hazard import Geometry, HazardScorer
    from modules.perception.tracker import Tracker
    from modules.perception.detector import Detection
    geo = Geometry(1280, 720)

    def run():
        s, tr, ev = HazardScorer(geo), Tracker(), []
        for k in range(10):
            ev += s.update(tr.update([Detection("bottle", 0.9, (600, 300, 700, 500))], k * 0.2), k * 0.2)
        return ev
    assert run() == []
    monkeypatch.setattr(config, "GENERAL_AUTO_ANNOUNCE", True)
    assert [e.cls for e in run()] == ["bottle"]
