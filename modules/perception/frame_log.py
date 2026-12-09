"""Camera frames next to the sensor logs, so a beep in the CSV can be matched to what the wearer saw.

sw-reflex writes one CSV per range sensor to logs/<run>/ and points logs/current at that run
(reflex/src/core/sensor_log.h). FrameLogger saves small JPEGs to logs/current/frames/:

  * one frame every FRAME_LOG_INTERVAL_S seconds (default 2 s), named <t_wall>.jpg
  * one frame for every reflex beep, named <t_wall>_beep_<sensor>.jpg

<t_wall> is Unix time with milliseconds, the same clock as the CSVs' t_wall column, so
"which frame belongs to this beep row?" is a nearest-timestamp lookup.

How it stays out of the way of the hazard pipeline:
  * PerceptionEngine hands over every frame it processes (on_frame). We only keep a reference to
    the newest one: no copy, no camera access of our own (the camera can only be read by one
    thread without stealing frames from the detector).
  * Encoding and writing happen in our own thread. If the card is slow, frames are skipped rather
    than slowing detection: the request queue holds at most 4 items.
  * 640 px wide, JPEG quality 70: ~30-40 KB per frame, ~60-70 MB per hour at one frame every 2 s.
  * Nothing is written while the card has less than FRAME_LOG_MIN_FREE_MB free. Old runs are
    deleted by sw-reflex (keep_runs), frames included.
"""
import os
import queue
import shutil
import threading
import time

import config


class FrameLogger:
    def __init__(self, log_dir=None, interval_s=None, width=None, quality=None, min_free_mb=None,
                 clock=time.time, mono=time.monotonic):
        self.log_dir = str(log_dir or config.FRAME_LOG_DIR)
        self.interval_s = config.FRAME_LOG_INTERVAL_S if interval_s is None else interval_s
        self.width = width or config.FRAME_LOG_WIDTH
        self.quality = quality or config.FRAME_LOG_QUALITY
        self.min_free_mb = config.FRAME_LOG_MIN_FREE_MB if min_free_mb is None else min_free_mb
        self._clock, self._mono = clock, mono

        self._lock = threading.Lock()
        self._latest = None               # (frame, t_mono) of the newest processed frame
        self._requests = queue.Queue(maxsize=4)
        self._thread = None
        self._last_periodic = None        # t_mono of the last periodic save
        self.saved = 0
        self.skipped = 0
        self._warned = False

    # ---- called from other threads ----------------------------------------------------------------

    def on_frame(self, frame, t_mono):
        """PerceptionEngine calls this for every frame it processed (cheap: stores a reference)."""
        with self._lock:
            self._latest = (frame, t_mono)
        if self._last_periodic is None or t_mono - self._last_periodic >= self.interval_s:
            self._last_periodic = t_mono
            self._request("")

    def on_beep(self, msg):
        """Reflex beep event {"type": "beep", "sensor": "sonar", "mm": 958, ...}: save the newest frame."""
        self._request("_beep_" + str(msg.get("sensor", "unknown")))

    def start(self):
        self._thread = threading.Thread(target=self._run, name="FrameLogger", daemon=True)
        self._thread.start()

    def stop(self):
        """Write what is still queued, then end the worker (None = stop marker, queued last)."""
        if self._thread is None:
            return
        try:
            self._requests.put(None, timeout=3)
        except queue.Full:
            pass
        self._thread.join(timeout=5)

    # ---- worker -----------------------------------------------------------------------------------

    def _request(self, suffix):
        try:
            self._requests.put_nowait(suffix)
        except queue.Full:
            self.skipped += 1             # card too slow right now: drop this frame, never block

    def _run(self):
        while True:
            suffix = self._requests.get()
            if suffix is None:
                break
            with self._lock:
                latest = self._latest
            if latest is None:
                continue
            try:
                self.save(latest[0], latest[1], suffix)
            except Exception as e:        # logging must never take the system down
                self._warn(f"frame not saved: {type(e).__name__}: {e}")

    def frames_dir(self):
        """logs/current/frames of the reflex's current run, or None if there is no run folder."""
        current = os.path.join(self.log_dir, "current")
        if not os.path.isdir(current):
            return None
        return os.path.join(os.path.realpath(current), "frames")

    def save(self, frame, t_mono, suffix=""):
        """Write one JPEG. Returns its path, or None if nothing was written."""
        import cv2
        out_dir = self.frames_dir()
        if out_dir is None:
            self._warn(f"no {self.log_dir}/current (sw-reflex logging off?): frames not saved")
            return None
        if shutil.disk_usage(self.log_dir).free < self.min_free_mb * 1024 * 1024:
            self._warn(f"less than {self.min_free_mb} MB free: frames not saved")
            return None
        os.makedirs(out_dir, exist_ok=True)
        # the frame's capture time on the wall clock (the CSVs use wall time too)
        t_wall = self._clock() - (self._mono() - t_mono)
        h, w = frame.shape[:2]
        if w > self.width:
            frame = cv2.resize(frame, (self.width, int(h * self.width / w)), interpolation=cv2.INTER_AREA)
        path = os.path.join(out_dir, f"{t_wall:.3f}{suffix}.jpg")
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, int(self.quality)])
        if not ok:
            return None
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(buf.tobytes())
        os.replace(tmp, path)             # never leave a half-written .jpg behind
        self.saved += 1
        return path

    def _warn(self, text):
        if not self._warned:              # once per run, not once per frame
            self._warned = True
            print(f"[FRAMES] {text}")
