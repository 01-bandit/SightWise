"""main.py wiring: flags, the perception thread's alert path and score fallback, frame dropping.

Checks the glue between the parts without real hardware:
  * the command-line flags parse as documented (laptop vs Pi defaults);
  * a hazard event from the perception thread reaches the sink as a priority-1 catalog clip;
  * hazard_score() raising NotImplementedError makes the engine use the provisional stand-in;
  * only the newest frame is processed (stale frames are counted as skipped);
  * floor events are kept for "what is in front of me";
  * the video source plays in real time and drops frames, newest-frame-only.
"""
import numpy as np
import pytest

import main
from modules.perception import engine as engine_mod
from modules.perception.provisional import provisional_hazard_score
from modules.speech import phrases
from tests.unit.test_router import FakeModel, FakeSink


def test_flags_defaults_and_laptop():
    a = main.parse_args([])
    assert a.source == "picam" and not a.no_reflex and not a.display and not a.text_commands
    a = main.parse_args(["--source", "0", "--height", "0.75", "--tilt", "0", "--no-reflex",
                         "--display", "--text-commands", "--mode", "outdoor"])
    assert (a.source, a.height, a.tilt, a.mode) == ("0", 0.75, 0.0, "outdoor")
    assert a.no_reflex and a.display and a.text_commands


def test_score_fn_fallback(monkeypatch):
    # Real hazard_score() is used once written; while it raises NotImplementedError the engine
    # falls back to the provisional stand-in (safety net, logged once).
    try:
        engine_mod.hazard_score(1.0, 2.0, 0.0, "ahead")
        assert engine_mod.pick_score_fn() is engine_mod.hazard_score
    except NotImplementedError:
        assert engine_mod.pick_score_fn() is provisional_hazard_score

    def todo(*a):
        raise NotImplementedError
    monkeypatch.setattr(engine_mod, "hazard_score", todo)
    assert engine_mod.pick_score_fn() is provisional_hazard_score


def test_provisional_formula_values():
    s = provisional_hazard_score
    assert s(1.0, 0.5, 0.0, "ahead") == pytest.approx(1.0)
    assert s(1.0, 4.0, 0.0, "ahead") == 0.0
    assert s(1.0, None, 0.0, "ahead") == pytest.approx(0.2)
    assert s(1.0, 2.25, 0.0, "left") == pytest.approx(0.5 * 0.7)
    assert s(1.0, 2.25, 2.9, "ahead") == pytest.approx(0.5 * 1.5)   # fast approach: +50 % cap
    assert 0.0 <= s(1.0, 0.0, 10.0, "ahead") <= 1.0


class SkippingSource:
    """Each call jumps 3 sequence numbers ahead, as if the detector were slower than the camera."""
    def __init__(self):
        self.seq = 0
        self.frame = np.zeros((720, 1280, 3), np.uint8)

    def latest(self):
        self.seq += 3
        return self.frame, self.seq / 30.0, self.seq


def test_hazard_event_reaches_sink_as_p1_clip_and_stale_frames_skipped():
    sink = FakeSink()
    eng = engine_mod.PerceptionEngine(SkippingSource(), sink, mode="indoor",
                                      model_loader=FakeModel, score_fn=lambda *a: 0.9)
    for _ in range(4):
        eng.step()
    assert len(sink.said) == 1                       # one alert, then the cooldown holds
    pid, prio = sink.said[0]
    assert prio == 1 and pid.startswith("chair_ahead_") and pid in phrases.PHRASES
    assert eng.frames_skipped == 2 * 3               # 2 frames overwritten between each processed one


def test_same_frame_not_processed_twice():
    class Still:
        frame = np.zeros((720, 1280, 3), np.uint8)

        def latest(self):
            return self.frame, 0.0, 7
    eng = engine_mod.PerceptionEngine(Still(), FakeSink(), model_loader=FakeModel, score_fn=lambda *a: 0)
    assert eng.step() is True
    assert eng.step() is False and eng.frames_done == 1


def test_floor_event_in_world_model_answer():
    eng = engine_mod.PerceptionEngine(SkippingSource(), FakeSink(), model_loader=FakeModel,
                                      score_fn=lambda *a: 0.0)
    for _ in range(3):
        eng.step()
    eng.set_floor({"type": "floor", "state": "drop"})
    text = eng.describe()
    assert "Chair ahead" in text and phrases.text("floor_drop") in text


def test_video_source_newest_frame_only(tmp_path):
    cv2 = pytest.importorskip("cv2")
    import time
    from modules.perception.sources import OpenCVSource
    path = str(tmp_path / "v.avi")
    w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 30, (64, 48))
    for i in range(60):
        w.write(np.full((48, 64, 3), i, np.uint8))
    w.release()
    src = OpenCVSource(path)
    assert src.start()
    time.sleep(0.5)                                  # half a second of real time
    frame, t, seq = src.latest()
    assert 8 <= seq <= 22 and t == pytest.approx((seq - 1) / 30.0)   # paced at 30 fps, file clock
    time.sleep(2.0)
    assert src.finished
    src.stop()

