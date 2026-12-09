"""Side-mounted camera: frames are turned upright and the field of view swaps (2026-12-09)."""
import importlib
import sys
import types

import numpy as np
import pytest

pytest.importorskip("cv2")


@pytest.fixture
def camera_module(monkeypatch):
    # hardware/camera.py imports picamera2, which only exists on the Pi: give it a stand-in.
    monkeypatch.setitem(sys.modules, "picamera2", types.SimpleNamespace(Picamera2=object))
    sys.modules.pop("hardware.camera", None)
    return importlib.import_module("hardware.camera")


def marked_landscape():
    """1280x720 frame, as the side-mounted sensor delivers it: floor (white) on the RIGHT edge."""
    f = np.zeros((720, 1280, 3), dtype=np.uint8)
    f[:, -100:] = 255
    return f


def test_rotate_90_puts_the_floor_at_the_bottom(camera_module):
    out = camera_module.upright(marked_landscape(), rotation=90)
    assert out.shape == (1280, 720, 3)               # portrait
    assert out[-50:, :].min() == 255                 # bottom rows = the old right edge = floor
    assert out[:50, :].max() == 0


def test_rotation_zero_and_none_frame_are_untouched(camera_module):
    f = marked_landscape()
    assert camera_module.upright(f, rotation=0) is f
    assert camera_module.upright(None, rotation=90) is None


def test_handler_reports_portrait_size(camera_module):
    import config
    h = camera_module.CameraHandler()
    if config.CAMERA_ROTATION in (90, 270):
        assert (h.width, h.height) == (720, 1280)


def test_fov_follows_the_rotation():
    import config
    if config.CAMERA_ROTATION in (90, 270):
        assert (config.CAMERA_HFOV_DEG, config.CAMERA_VFOV_DEG) == (41.0, 66.0)
    else:
        assert (config.CAMERA_HFOV_DEG, config.CAMERA_VFOV_DEG) == (66.0, 41.0)
