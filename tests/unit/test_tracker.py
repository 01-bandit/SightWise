"""Step 3.3: stable IDs through 3 missed frames, new ID for a new object, classes never mix."""
from modules.perception.detector import Detection
from modules.perception.tracker import Tracker, iou


def det(x, cls="chair", w=100, h=200, y=300):
    return Detection(cls, 0.9, (x, y, x + w, y + h))


def run(tracker, frames, dt=0.2):
    out = []
    for i, dets in enumerate(frames):
        out.append(tracker.update(dets, i * dt))
    return out


def test_iou_basics():
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
    assert abs(iou((0, 0, 10, 10), (5, 0, 15, 10)) - 1 / 3) < 1e-9


def test_id_kept_through_three_missed_frames():
    t = Tracker()
    # object drifts right 10 px per frame, disappears for 3 frames, comes back where expected
    frames = [[det(100 + 10 * i)] for i in range(4)] + [[], [], []] + [[det(170)]]
    out = run(t, frames)
    ids = {tr.id for frame in out for tr in frame}
    assert ids == {1}
    assert [tr.id for tr in out[-1]] == [1]


def test_new_id_after_four_missed_frames():
    t = Tracker()
    frames = [[det(100)] for _ in range(3)] + [[], [], [], []] + [[det(100)], [det(100)]]
    out = run(t, frames)
    assert [tr.id for tr in out[-1]] == [2]


def test_new_object_gets_new_id_and_needs_two_hits():
    t = Tracker()
    out = run(t, [[det(100)], [det(100)], [det(100), det(600)], [det(100), det(600)]])
    assert [tr.id for tr in out[2]] == [1]           # new object not confirmed yet
    assert sorted(tr.id for tr in out[3]) == [1, 2]


def test_different_class_same_place_is_not_matched():
    t = Tracker()
    out = run(t, [[det(100)], [det(100)], [det(100, cls="table")], [det(100, cls="table")]])
    assert [tr.cls for tr in out[3]] == ["table"]
    assert out[3][0].id != out[1][0].id


def test_growth_positive_when_box_grows():
    t = Tracker()
    frames = [[Detection("chair", 0.9, (300 - 5 * i, 300 - 10 * i, 400 + 5 * i, 500 + 10 * i))] for i in range(10)]
    out = run(t, frames)
    assert out[-1][0].growth > 0
