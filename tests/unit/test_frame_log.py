"""FrameLogger: frames land in logs/current/frames with wall-clock names, and it never blocks."""
import os

import numpy as np
import pytest

from modules.perception.frame_log import FrameLogger

cv2 = pytest.importorskip("cv2")


def make_run(tmp_path, name="2026-12-09_10-00-00"):
    (tmp_path / name).mkdir()
    os.symlink(name, tmp_path / "current")
    return tmp_path / name


def logger(tmp_path, **kw):
    # fake clocks: wall = 1000.0 s while monotonic = 50.0 s
    kw.setdefault("min_free_mb", 0)
    return FrameLogger(log_dir=tmp_path, interval_s=2.0, width=640, quality=70,
                       clock=lambda: 1000.0, mono=lambda: 50.0, **kw)


def frame():
    return np.full((720, 1280, 3), 128, dtype=np.uint8)


def test_save_names_by_capture_wall_time_and_shrinks(tmp_path):
    run = make_run(tmp_path)
    path = logger(tmp_path).save(frame(), t_mono=49.5, suffix="_beep_sonar")
    # captured 0.5 s before "now" on the monotonic clock -> 999.5 on the wall clock
    assert path == str(run / "frames" / "999.500_beep_sonar.jpg")
    img = cv2.imread(path)
    assert img.shape == (360, 640, 3)
    assert not any(n.endswith(".tmp") for n in os.listdir(run / "frames"))


def test_no_current_run_means_no_files(tmp_path, capsys):
    fl = logger(tmp_path)
    assert fl.save(frame(), 50.0) is None
    assert fl.save(frame(), 50.0) is None
    assert capsys.readouterr().out.count("[FRAMES]") == 1     # warned once, not per frame
    assert os.listdir(tmp_path) == []


def test_card_full_means_no_files(tmp_path):
    run = make_run(tmp_path)
    fl = logger(tmp_path, min_free_mb=1 << 40)
    assert fl.save(frame(), 50.0) is None
    assert not (run / "frames").exists()


def test_periodic_requests_follow_the_interval(tmp_path):
    fl = logger(tmp_path)
    for t in [0.0, 0.5, 1.0, 1.9, 2.0, 3.0, 4.1]:
        fl.on_frame(frame(), t)
    # saves requested at 0.0, 2.0 and 4.1 (the worker is not running, so they wait in the queue)
    assert fl._requests.qsize() == 3


def test_full_queue_drops_instead_of_blocking(tmp_path):
    fl = logger(tmp_path)
    for _ in range(10):
        fl.on_beep({"sensor": "tof_left"})
    assert fl._requests.qsize() == 4
    assert fl.skipped == 6


def test_worker_saves_beep_frame_end_to_end(tmp_path):
    run = make_run(tmp_path)
    fl = FrameLogger(log_dir=tmp_path, interval_s=1e9, min_free_mb=0)   # real clocks
    fl.start()
    try:
        fl.on_frame(frame(), __import__("time").monotonic())             # also queues 1 periodic save
        fl.on_beep({"sensor": "tof_right"})
    finally:
        fl.stop()
    names = sorted(os.listdir(run / "frames"))
    assert len(names) == 2
    assert any(n.endswith("_beep_tof_right.jpg") for n in names)
