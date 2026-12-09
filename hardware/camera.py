"""Raspberry Pi Camera Module 3 handler (plan step 3.1, decision D8).

Two modes:
  * a 1280x720 stream for detection: the sensor runs its 2304x1296 binned mode (full field of
    view, up to 56 fps) and the camera's own ISP scales it to 720p, so the CPU never touches the
    12 MP image. Measured on the Pi (docs/probes_camera.md, 2026-11-30): capture 72 -> 5 ms.
  * capture_still(): one full-resolution 4608x2592 frame with a fresh autofocus, for reading
    (OCR) and currency, then straight back to the stream.

Colour order: Picamera2's "RGB888" format is stored as B,G,R in memory (Picamera2 manual,
"Pixel formats"), which is exactly OpenCV's BGR. The old code converted it with COLOR_RGB2BGR,
which SWAPPED red and blue before YOLO and the currency model (an orange blanket came out blue,
see docs/probes_camera.md). Frames are now returned as they come: already BGR.

Rotation: the camera is mounted on its side (config.CAMERA_ROTATION, 2026-12-09), so every frame and
still is turned upright here, once, before any other module sees it. cv2.rotate by 90 degrees is a
pure pixel re-arrangement (no interpolation, ~2 ms for 720p on the Pi).
"""
import time

import cv2
from picamera2 import Picamera2

import config

STREAM_SIZE = (1280, 720)       # what the detector sees (it letterboxes to 416/512 anyway)
SENSOR_MODE = (2304, 1296)      # IMX708 2x2 binned mode: full field of view, 56 fps max
STILL_SIZE = (4608, 2592)       # full resolution, for OCR and currency
AF_CONTINUOUS, AF_AUTO = 2, 1   # libcamera AfMode values: 2 = keep refocusing, 1 = focus once on request
AF_FOCUSED = 2                  # libcamera AfState value reported when the lens is in focus

# clockwise degrees -> cv2.rotate code (0 = leave the frame alone)
_ROTATE_CODES = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}


def upright(frame, rotation=None):
    """Turn a frame from the side-mounted camera upright (config.CAMERA_ROTATION degrees clockwise)."""
    code = _ROTATE_CODES.get(config.CAMERA_ROTATION if rotation is None else rotation)
    return frame if frame is None or code is None else cv2.rotate(frame, code)


class CameraHandler:
    """Camera Module 3: 720p stream for detection, full-res still on request.

    The camera stays running; other modules ask for the latest frame (get_frame) or a still
    (capture_still) when they need one.
    """

    def __init__(self):
        self.camera = None
        self.is_running = False
        self.width, self.height = STREAM_SIZE
        if config.CAMERA_ROTATION in (90, 270):      # frames come out portrait after upright()
            self.width, self.height = self.height, self.width
        self._still_config = None

    def initialize(self):
        """Start the 720p stream with continuous autofocus."""
        if self.is_running:
            print("[CAMERA] Camera already running.")
            return True
        try:
            print("[CAMERA] Initializing Pi Camera V3...")
            self.camera = Picamera2()
            # video configuration: tuned for a steady stream (several buffers, no stalls)
            config = self.camera.create_video_configuration(
                main={"size": STREAM_SIZE, "format": "RGB888"},       # RGB888 = B,G,R bytes = OpenCV BGR
                sensor={"output_size": SENSOR_MODE, "bit_depth": 10},  # pick the binned full-FOV mode
                buffer_count=4,
            )
            self.camera.configure(config)
            # the still configuration is prepared once; capture_still() switches to it and back
            self._still_config = self.camera.create_still_configuration(
                main={"size": STILL_SIZE, "format": "RGB888"})
            self.camera.set_controls({"AfMode": AF_CONTINUOUS, "AfRange": 2, "FrameRate": 30.0})
            self.camera.start()
            time.sleep(1.0)        # let exposure and focus settle
            self.is_running = True
            print(f"[CAMERA] Camera started: {self.width}x{self.height} stream, full-res stills on request")
            return True
        except Exception as e:
            print("[CAMERA ERROR] Failed to initialize camera:")
            print(e)
            self.camera = None
            self.is_running = False
            return False

    def get_frame(self):
        """Latest 1280x720 frame as an OpenCV BGR array (no conversion needed), or None."""
        if not self.is_running or self.camera is None:
            print("[CAMERA] Camera is not running.")
            return None
        try:
            return upright(self.camera.capture_array("main"))
        except Exception as e:
            print("[CAMERA ERROR] Failed to capture frame:")
            print(e)
            return None

    def capture_still(self):
        """One full-resolution BGR frame with a fresh autofocus (for OCR and currency), or None.

        Continuous autofocus already keeps the lens focused during the stream, so a full refocus is
        only run when the camera reports it is NOT focused (AfState 2 = focused). Measured on the Pi
        (2026-11-30): 0.45 s per still with the same sharpness, against 0.8-2.5 s when refocusing
        every time. AfMode goes back to continuous afterwards, because Picamera2 restores the
        stream's controls after a mode switch (without that, a later still waited ~26 s).
        """
        if not self.is_running or self.camera is None:
            print("[CAMERA] Camera is not running.")
            return None
        if not config.STILL_FULL_RES:
            # 2026-12-10: OCR and currency use the 720x1280 stream frame. The full-resolution still
            # (sensor mode switch + autofocus check) added ~0.5-2.5 s to every "read text".
            return self.get_frame()
        try:
            # "focused" must hold on two consecutive frames: while continuous AF is still settling it
            # can report focused for one frame (measured: one soft still in four without this check)
            states = [self.camera.capture_metadata().get("AfState") for _ in range(2)]
            if any(s != AF_FOCUSED for s in states):
                self.camera.set_controls({"AfMode": AF_AUTO})
                self.camera.autofocus_cycle()       # blocks until focused
                self.camera.set_controls({"AfMode": AF_CONTINUOUS})
            return upright(self.camera.switch_mode_and_capture_array(self._still_config, "main"))
        except Exception as e:
            print("[CAMERA ERROR] Failed to capture still:")
            print(e)
            try:
                self.camera.set_controls({"AfMode": AF_CONTINUOUS})
            except Exception:
                pass
            return None

    def get_frame_for_display(self, max_width=1280):
        """A frame for VNC/display, shrunk if wider than max_width (the stream is already 1280)."""
        frame = self.get_frame()
        if frame is None:
            return None
        height, width = frame.shape[:2]
        if width > max_width:
            scale = max_width / width
            frame = cv2.resize(frame, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)
        return frame

    def release(self):
        """Stop and release the camera."""
        if self.camera is not None:
            try:
                self.camera.stop()
            except Exception:
                pass
            try:
                self.camera.close()
            except Exception:
                pass
        self.camera = None
        self.is_running = False
        print("[CAMERA] Camera released.")

    def __del__(self):
        self.release()
