"""Phase 1.3 probe: what does the camera cost at each resolution, and how fast is a full-res still?

Compares, on the Pi, with sightwise.service stopped:
  A  "current"  4608x2592 RGB888 stream (what main.py does today)
  B  "stream"   1280x720 RGB888 main stream from the 2304x1296 binned sensor mode (full field of view)
For each: capture_array() time, the RGB->BGR copy the current code adds, frames/s, CPU % of this
process, and the indoor detector's time on that frame size (YOLO letterboxes every frame to 416).
Then from B: switch to a full-res 4608x2592 still with an autofocus cycle and back
(what reading/currency will do), timed end to end.

Run:  venv/bin/python tools/probes/camera_modes.py --seconds 20
Writes docs/probes_camera.md.

Note on colour order: Picamera2's "RGB888" format is stored as B,G,R in memory, which is already
OpenCV's BGR order (Picamera2 manual, "Pixel formats"). The current CameraHandler converts it with
COLOR_RGB2BGR, which SWAPS red and blue before YOLO. This probe saves one frame each way
(docs/probe_frame_raw.jpg, docs/probe_frame_converted.jpg): the one with natural colours shows
which order is right.
"""
from __future__ import annotations

import argparse
import os
import resource
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
os.chdir(REPO)

import cv2  # noqa: E402
from picamera2 import Picamera2  # noqa: E402

FULL = (4608, 2592)
BINNED = (2304, 1296)
STREAM = (1280, 720)


def pct(v, q):
    s = sorted(v)
    return s[min(len(s) - 1, round(q * (len(s) - 1)))] if s else float("nan")


def cpu_s():
    r = resource.getrusage(resource.RUSAGE_SELF)
    return r.ru_utime + r.ru_stime


def load_detector():
    from core.model_manager import VisionManager
    from modules.indoor.detector import IndoorDetector
    vision = VisionManager()
    model = vision.load_model("indoor")
    return vision, model, IndoorDetector()


def measure(cam, seconds, detector=None, model=None, convert=True):
    """Capture for `seconds`; returns per-stage lists in ms plus CPU %."""
    cap, conv, det = [], [], []
    frames = 0
    c0, t0 = cpu_s(), time.perf_counter()
    while time.perf_counter() - t0 < seconds:
        a = time.perf_counter()
        frame = cam.capture_array("main")
        b = time.perf_counter()
        if convert:
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        c = time.perf_counter()
        if detector is not None:
            detector.detect_and_describe(frame, model)
        d = time.perf_counter()
        cap.append((b - a) * 1000); conv.append((c - b) * 1000); det.append((d - c) * 1000)
        frames += 1
    wall = time.perf_counter() - t0
    return {"capture": cap, "convert": conv, "detect": det, "fps": frames / wall,
            "cpu_pct": 100 * (cpu_s() - c0) / wall, "shape": frame.shape}


def still_cycle(cam, runs=5):
    """Stream B → autofocus cycle + full-res still → back to stream. Returns ms per run."""
    still_cfg = cam.create_still_configuration(main={"size": FULL, "format": "RGB888"})
    out = []
    for _ in range(runs):
        t0 = time.perf_counter()
        ok = cam.autofocus_cycle()          # one-shot AF on the current stream, then lock
        t_af = time.perf_counter()
        arr = cam.switch_mode_and_capture_array(still_cfg, "main")
        t1 = time.perf_counter()
        out.append({"af_ms": (t_af - t0) * 1000, "switch_capture_ms": (t1 - t_af) * 1000,
                    "total_ms": (t1 - t0) * 1000, "af_ok": ok, "shape": arr.shape})
    return out


def row(name, v):
    return f"| {name} | {len(v)} | {pct(v, .5):.1f} | {pct(v, .95):.1f} | {max(v) if v else float('nan'):.1f} |"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=20)
    ap.add_argument("--no-detect", action="store_true", help="camera cost only")
    args = ap.parse_args()

    vision, model, detector = (None, None, None) if args.no_detect else load_detector()
    results = {}

    # A: today's configuration
    cam = Picamera2()
    cam.configure(cam.create_preview_configuration(main={"size": FULL, "format": "RGB888"}))
    cam.set_controls({"AfMode": 2, "AfRange": 2})
    cam.start(); time.sleep(2)
    results["A current 4608x2592"] = measure(cam, args.seconds, detector, model, convert=True)
    cam.stop(); cam.close()

    # B: 720p stream from the binned full-FOV sensor mode, no colour conversion
    cam = Picamera2()
    cfg = cam.create_video_configuration(main={"size": STREAM, "format": "RGB888"},
                                         sensor={"output_size": BINNED, "bit_depth": 10},
                                         buffer_count=4, queue=True)
    cam.configure(cfg)
    cam.set_controls({"AfMode": 2, "AfRange": 2, "FrameRate": 30.0})
    cam.start(); time.sleep(2)
    results["B stream 1280x720"] = measure(cam, args.seconds, detector, model, convert=False)
    cam_only = measure(cam, min(10, args.seconds), None, None, convert=False)

    frame = cam.capture_array("main")
    cv2.imwrite("docs/probe_frame_raw.jpg", frame)
    cv2.imwrite("docs/probe_frame_converted.jpg", cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))

    cam.set_controls({"AfMode": 1})          # manual-trigger AF for the still cycle
    stills = still_cycle(cam)
    sensor_mode = cam.camera_configuration()["sensor"]
    cam.stop(); cam.close()
    if vision is not None:
        vision.unload_model()

    lines = ["# Camera modes probe (Phase 1.3)", "",
             f"- Date: {time.strftime('%Y-%m-%d %H:%M')} · {args.seconds} s per mode · indoor model "
             f"{'not loaded (--no-detect)' if args.no_detect else 'loaded'}",
             f"- Stream B sensor mode: {sensor_mode}", ""]
    for name, r in results.items():
        lines += [f"## {name}", "", f"- frame {r['shape']}, {r['fps']:.2f} frames/s, this process {r['cpu_pct']:.0f} % CPU "
                  "(100 % = one core)", "", "| stage | n | p50 ms | p95 ms | max ms |", "|---|---|---|---|---|",
                  row("capture_array", r["capture"]), row("RGB→BGR copy", r["convert"]), row("detect (indoor)", r["detect"]), ""]
    lines += ["## B camera only (no detector)", "",
              f"- {cam_only['fps']:.1f} frames/s, {cam_only['cpu_pct']:.0f} % CPU, capture p50 {pct(cam_only['capture'], .5):.1f} ms", "",
              "## Full-res still from stream B (autofocus cycle + switch + capture + back)", "",
              "| run | AF ms | switch+capture ms | total ms | AF ok | shape |", "|---|---|---|---|---|---|"]
    for i, s in enumerate(stills):
        lines.append(f"| {i + 1} | {s['af_ms']:.0f} | {s['switch_capture_ms']:.0f} | {s['total_ms']:.0f} | {s['af_ok']} | {s['shape']} |")
    lines += ["", "Colour check: open docs/probe_frame_raw.jpg and docs/probe_frame_converted.jpg; the natural-looking "
              "one shows the right order (see the note at the top of tools/probes/camera_modes.py)."]
    text = "\n".join(lines) + "\n"
    Path("docs/probes_camera.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
