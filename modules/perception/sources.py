"""Frame sources: where the perception thread gets its camera frames from.

Why an abstraction: the same perception code must run on
  * the Pi with the Camera Module 3 (hardware/camera.py, Picamera2),
  * the laptop webcam (--source 0), and
  * a recorded video (--source walk.mp4), for repeatable laptop tests and the report's video runs.

Every source offers the same small interface:
    start() -> bool          open the camera / file
    latest() -> (frame, t, seq) or None
                             the NEWEST frame only. `seq` counts frames, so the caller can tell
                             "same frame as last time" apart from a new one; `t` is the capture time
                             in seconds (the tracker uses it to compute speeds).
    get_frame()              newest frame, for the command router (scan fallback)
    capture_still()          a full-resolution still (Pi) / the newest frame (laptop) for OCR, currency
    stop()

"Newest frame only" matters: detection takes ~180 ms on the Pi while the camera delivers a frame
every 33 ms. If we processed every frame in order we would fall further and further behind and warn
about where a chair WAS seconds ago. So old frames are simply overwritten (a single-slot buffer).
"""

import threading
import time

import cv2


class OpenCVSource:
    """Webcam index or video file, read by a background thread into a single-slot buffer."""

    def __init__(self, source, loop=False):
        self.source = source
        self.is_file = not str(source).isdigit()
        self.loop = loop                     # restart a video file at the end (long laptop runs)
        self.finished = False                # video file reached its end (and loop is off)
        self._cap = None
        self._lock = threading.Lock()
        self._slot = None                    # (frame, t, seq) of the newest frame
        self._seq = 0
        self._stop = threading.Event()
        self._thread = None
        self.fps = 30.0

    def start(self):
        self._cap = cv2.VideoCapture(int(self.source) if not self.is_file else str(self.source))
        if not self._cap.isOpened():
            print(f"[SOURCE] Cannot open {self.source}")
            return False
        self.fps = self._cap.get(cv2.CAP_PROP_FPS) or 30.0
        self._thread = threading.Thread(target=self._reader, name="FrameReader", daemon=True)
        self._thread.start()
        kind = "video file" if self.is_file else "webcam"
        print(f"[SOURCE] {kind} {self.source} open at {self.fps:.0f} fps")
        return True

    def _reader(self):
        n = 0                                # frame number inside the file
        t_start = time.monotonic()
        while not self._stop.is_set():
            ok, frame = self._cap.read()
            if not ok:
                if self.is_file and self.loop:
                    self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                self.finished = True
                print("[SOURCE] End of video.")
                return
            if self.is_file:
                # Play the file in real time: wait until this frame's moment comes. Then frames that
                # the detector is too slow for are overwritten, exactly as with a live camera.
                # The timestamp is the file's own clock, so speeds are right even when frames drop.
                t = n / self.fps
                delay = t_start + t - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                n += 1                       # keeps counting through a loop, so time never goes back
            else:
                t = time.monotonic()
            with self._lock:
                self._seq += 1
                self._slot = (frame, t, self._seq)

    def latest(self):
        with self._lock:
            return self._slot

    def get_frame(self):
        slot = self.latest()
        return None if slot is None else slot[0].copy()

    def capture_still(self):
        # A webcam has no separate still mode: the newest frame is the best we have.
        return self.get_frame()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
        if self._cap is not None:
            self._cap.release()


class PiCameraSource:
    """Camera Module 3 through hardware/camera.py (the 720p stream + full-res stills)."""

    def __init__(self):
        from hardware.camera import CameraHandler   # imported here: picamera2 only exists on the Pi
        self.cam = CameraHandler()
        self.finished = False
        self.is_file = False
        # One lock around every camera call: capture_still() switches the sensor mode, and a stream
        # capture from the perception thread in the middle of that switch would fail.
        self._lock = threading.Lock()
        self._seq = 0

    def start(self):
        return self.cam.initialize()

    def latest(self):
        # Picamera2's capture_array waits for the next frame from the camera, so this is always
        # fresh: no reader thread or buffer is needed here.
        with self._lock:
            frame = self.cam.get_frame()
        if frame is None:
            return None
        self._seq += 1
        return frame, time.monotonic(), self._seq

    def get_frame(self):
        with self._lock:
            return self.cam.get_frame()

    def capture_still(self):
        with self._lock:
            return self.cam.capture_still()

    def stop(self):
        self.cam.release()


def open_source(source, loop=False):
    """'picam' -> Pi camera; a number -> webcam; anything else -> video file path."""
    if source == "picam":
        return PiCameraSource()
    return OpenCVSource(source, loop=loop)
