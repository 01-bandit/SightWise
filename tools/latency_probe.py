"""Phase 0.3 baseline: time every stage of the CURRENT SightWise pipeline on the Pi.

Per camera frame it times:
  capture   CameraHandler.get_frame()  (today: full 4608x2592 frame + RGB->BGR copy)
  detect    <Mode>Detector.detect_and_describe(frame, model)  (YOLO NCNN + describe loop)
  describe  <Mode>Detector.get_summary(descriptions)
  frame     capture + detect + describe = one "what's in front" without speech
Then, separately:
  tts_first_audio   espeak-ng start -> first ~46 ms of audio ready on its stdout
  aplay_50ms_clip   start aplay -> a 50 ms silent clip finished (process + device open cost)

Run on the Pi from anywhere, with sightwise.service stopped (one process owns the camera):
  venv/bin/python tools/latency_probe.py --seconds 60
Writes docs/baseline.md and prints the same table.
"""
from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
import tempfile
import time
import wave
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
os.chdir(REPO)

AUDIO_DEVICE = "plughw:Headphones"
TTS_PHRASES = [
    "Chair on center, close.",
    "I can see chair on center, close, table on left, normal distance, door on right, far.",
]


def pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def soc_temp() -> float:
    try:
        return int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
    except OSError:
        return float("nan")


def throttled() -> str:
    try:
        out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True)
        return out.stdout.strip()
    except FileNotFoundError:
        return "n/a"


def rss_mb() -> float:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return float("nan")


def ms_since(t0: float) -> float:
    return (time.perf_counter() - t0) * 1000


def run_mode(mode: str, camera, seconds: int, warmup: int) -> dict:
    from core.model_manager import VisionManager
    from modules.indoor.detector import IndoorDetector
    from modules.outdoor.detector import OutdoorDetector

    vision = VisionManager()
    t0 = time.perf_counter()
    model = vision.load_model(mode)
    if model is None:
        raise SystemExit(f"[PROBE] could not load the {mode} model, see the message above")
    detector = IndoorDetector() if mode == "indoor" else OutdoorDetector()

    for _ in range(warmup):
        detector.detect_and_describe(camera.get_frame(), model)
    load_s = time.perf_counter() - t0

    stages: dict[str, list[float]] = {"capture": [], "detect": [], "describe": [], "frame": []}
    missed = 0
    frame_shape = None
    summary = ""
    temp_start = soc_temp()
    deadline = time.perf_counter() + seconds

    while time.perf_counter() < deadline:
        t_start = time.perf_counter()
        frame = camera.get_frame()
        t_captured = time.perf_counter()
        if frame is None:
            missed += 1
            continue
        frame_shape = frame.shape
        descriptions = detector.detect_and_describe(frame, model)
        t_detected = time.perf_counter()
        summary = detector.get_summary(descriptions)
        t_done = time.perf_counter()

        stages["capture"].append((t_captured - t_start) * 1000)
        stages["detect"].append((t_detected - t_captured) * 1000)
        stages["describe"].append((t_done - t_detected) * 1000)
        stages["frame"].append((t_done - t_start) * 1000)

    result = {
        "mode": mode,
        "model_path": vision.MODELS[mode],
        "load_and_warmup_s": load_s,
        "stages": stages,
        "missed_frames": missed,
        "frame_shape": frame_shape,
        "last_summary": summary,
        "temp_start": temp_start,
        "temp_end": soc_temp(),
        "rss_mb": rss_mb(),
    }
    vision.unload_model()
    return result


def tts_first_audio(runs: int) -> list[float]:
    header_plus_audio = 44 + 2048  # WAV header + 2048 bytes = ~46 ms at 22050 Hz, 16-bit mono
    times = []
    for i in range(runs):
        text = TTS_PHRASES[i % len(TTS_PHRASES)]
        t0 = time.perf_counter()
        proc = subprocess.Popen(
            ["espeak-ng", "-v", "en-us+f3", "-s", "150", "--stdout", text],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        proc.stdout.read(header_plus_audio)
        times.append(ms_since(t0))
        proc.stdout.read()
        proc.wait()
    return times


def aplay_clip(runs: int) -> list[float]:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        clip = tmp.name
    with wave.open(clip, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"\x00\x00" * int(22050 * 0.05))
    times = []
    for _ in range(runs):
        t0 = time.perf_counter()
        subprocess.run(["aplay", "-q", "-D", AUDIO_DEVICE, clip], check=False)
        times.append(ms_since(t0))
    os.unlink(clip)
    return times


def row(name: str, values: list[float]) -> str:
    if not values:
        return f"| {name} | 0 | | | |"
    return (f"| {name} | {len(values)} | {pct(values, 0.50):.1f} | "
            f"{pct(values, 0.95):.1f} | {max(values):.1f} |")


def report(mode_results: list[dict], tts: list[float], aplay: list[float], seconds: int) -> str:
    lines = [
        "# Baseline latency (current code, before v3 changes)",
        "",
        f"- Date: {datetime.now():%Y-%m-%d %H:%M}",
        f"- Host: {platform.node()} · Python {platform.python_version()}",
        f"- Loop length per mode: {seconds} s · throttled at end: {throttled()}",
        "- Inherited numbers for comparison (test images, not the camera): "
        "indoor 416 NCNN 182 ms, outdoor 512 NCNN 257 ms end-to-end.",
        "",
    ]
    for r in mode_results:
        frame = r["stages"]["frame"]
        fps = 1000 / pct(frame, 0.50) if frame else 0
        lines += [
            f"## {r['mode']}",
            "",
            f"- Model: `{r['model_path']}` · load + warm-up {r['load_and_warmup_s']:.1f} s",
            f"- Camera frame: {r['frame_shape']} · missed frames: {r['missed_frames']}",
            f"- Throughput: {fps:.2f} frames/s (from p50 frame time)",
            f"- RSS after loop: {r['rss_mb']:.0f} MB · SoC {r['temp_start']:.1f} → {r['temp_end']:.1f} °C",
            f"- Last summary: \"{r['last_summary']}\"",
            "",
            "| stage | n | p50 ms | p95 ms | max ms |",
            "|---|---|---|---|---|",
        ]
        lines += [row(name, values) for name, values in r["stages"].items()]
        lines.append("")
    lines += [
        "## Audio",
        "",
        "| stage | n | p50 ms | p95 ms | max ms |",
        "|---|---|---|---|---|",
        row("tts_first_audio (espeak-ng)", tts),
        row("aplay_50ms_clip", aplay),
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seconds", type=int, default=60, help="timed loop length per mode")
    ap.add_argument("--modes", default="indoor,outdoor", help="comma list: indoor,outdoor")
    ap.add_argument("--warmup", type=int, default=5, help="untimed frames after loading a model")
    ap.add_argument("--tts-runs", type=int, default=10)
    args = ap.parse_args()

    from hardware.camera import CameraHandler

    camera = CameraHandler()
    if not camera.initialize():
        raise SystemExit("[PROBE] camera did not start. Is sightwise.service still running? "
                         "Check: systemctl status sightwise.service")
    try:
        results = [run_mode(m.strip(), camera, args.seconds, args.warmup)
                   for m in args.modes.split(",") if m.strip()]
    finally:
        camera.release()

    tts = tts_first_audio(args.tts_runs)
    aplay = aplay_clip(args.tts_runs)

    text = report(results, tts, aplay, args.seconds)
    out = REPO / "docs" / "baseline.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(text)
    print(text)
    print(f"\n[PROBE] written to {out}")


if __name__ == "__main__":
    main()
