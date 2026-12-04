"""Run the perception core live and print hazard events (plan step 3.4 verification).

  Laptop: ~/.venvs/sw/bin/python -m modules.perception.run --source 0 --tilt 0 --height 0.75
  Video:  ~/.venvs/sw/bin/python -m modules.perception.run --source walk.mp4
  Pi:     venv/bin/python -m modules.perception.run --source picam --log

On the laptop, pass the webcam's real height/tilt (a laptop on a desk is ~0.75 m, ~0° tilt), or
distances will be computed for glasses at 1.60 m / 13°.
"""

import argparse
import time

import cv2

from core.model_manager import VisionManager
from modules.perception.detector import Detector
from modules.perception.hazard import Geometry, HazardScorer
from modules.perception.tracker import Tracker


def frames(source):
    """Yield (frame, t) from the Pi camera, a webcam index, or a video file."""
    if source == "picam":
        from hardware.camera import CameraHandler
        cam = CameraHandler()
        cam.initialize()
        while True:
            yield cam.get_frame(), time.monotonic()
    cap = cv2.VideoCapture(int(source) if source.isdigit() else source)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    is_file = not source.isdigit()
    n = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            return
        # Video files: use the file's own clock, so speeds are right even if we process slower.
        yield frame, (n / fps if is_file else time.monotonic())
        n += 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="0", help="picam, webcam index, or video path")
    ap.add_argument("--mode", default="indoor", choices=["indoor", "outdoor"])
    ap.add_argument("--height", type=float, default=None, help="camera height in m (default config)")
    ap.add_argument("--tilt", type=float, default=None, help="camera tilt down in degrees (default config)")
    ap.add_argument("--log", action="store_true", help="also print every confirmed track per frame")
    args = ap.parse_args()

    model = __import__("ultralytics").YOLO(VisionManager.MODELS[args.mode], task="detect")
    detector, tracker, scorer = Detector(model), Tracker(), None

    for frame, t in frames(args.source):
        if frame is None:
            continue
        if scorer is None:   # geometry needs the real frame size
            h, w = frame.shape[:2]
            scorer = HazardScorer(Geometry(w, h, cam_height_m=args.height, tilt_deg=args.tilt))
        t0 = time.perf_counter()
        dets = detector.detect(frame)
        t1 = time.perf_counter()
        tracks = tracker.update(dets, t)
        events = scorer.update(tracks, t)
        t2 = time.perf_counter()
        if args.log:
            print(f"[{t:8.2f}] detect {1000*(t1-t0):5.0f} ms  track+score {1000*(t2-t1):4.1f} ms  "
                  + "  ".join(f"#{tr.id}:{tr.cls}" for tr in tracks))
        for e in events:
            d = f"{e.distance_m:.1f} m" if e.distance_m is not None else "? m"
            print(f"[{e.t:8.2f}] EVENT {e.cls} {e.side} {d} closing {e.closing_mps:+.1f} m/s score {e.score:.2f}")


if __name__ == "__main__":
    main()
