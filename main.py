"""SightWise main program: starts every part of the system and runs the command loop.

Threads started here (each keeps running on its own):
  * Perception (modules/perception/engine.py): camera -> YOLO -> tracker -> hazard scorer -> spoken
    hazard alerts. Starts at boot, runs until the SYSTEM shuts down, never stopped by a command.
  * Alert sink (modules/alerts/sink.py): the only owner of the speaker/headphones. Sends to the C++
    sw-reflex if it is running, else plays audio itself.
  * Safety fallback: when sw-reflex is not running, the old Python SafetyMonitor
    (modules/sensors/distance.py) watches the ToF sensor so a range alert still exists.
  * Navigation (inside modules/outdoor/navigation.py), started by voice, never blocks other commands.
  * Command input: the microphone (Vosk), or typed commands with --text-commands (laptop testing).

The main thread only waits for commands, answers them through the sink, and (with --display) shows
the camera picture with the tracked boxes.

Shutdown: only SIGTERM (systemctl stop / the hardware button's shutdown) or Ctrl+C stop the system.
Saying "goodbye" ends the conversation, nothing else (D17).

Laptop examples:
  ~/.venvs/sw/bin/python main.py --source 0 --height 0.75 --tilt 0 --no-reflex --text-commands
  ~/.venvs/sw/bin/python main.py --source cache/walk.mp4 --no-reflex --text-commands --display
  (add --mute, or SW_AUDIO_DEVICE=null, to log speech without playing it)
Pi (service):
  venv/bin/python main.py            (defaults: --source picam, geometry from config.py)
"""

import argparse
import queue
import signal
import threading
import time
import traceback

import config
from config import PROJECT_NAME
from core.assistant import Assistant
from core.command_router import CommandRouter
from core.model_manager import VisionManager
from modules.alerts.sink import make_sink, wav_duration_s
from modules.speech import phrases

# Typed only, and only with --text-commands: the person at the laptop keyboard may end a test run.
EXIT_WORDS = ["exit", "quit", "shutdown"]



def make_microphone(deaf_fn):
    """Speech recogniser chosen by config.STT_ENGINE: faster-whisper, else the Vosk fallback."""
    if config.STT_ENGINE in ("whisper", "moonshine"):
        try:
            from hardware.whisper_mic import WhisperMicrophone
            return WhisperMicrophone(deaf_fn=deaf_fn)
        except Exception as e:                       # package or model missing: keep a working mic
            print(f"[SYSTEM WARNING] {config.STT_ENGINE} unavailable ({type(e).__name__}: {e})")
            if config.STT_ENGINE == "moonshine":     # Moonshine broken: fall back to Whisper first
                try:
                    from hardware.whisper_mic import WhisperMicrophone, WhisperTranscriber
                    return WhisperMicrophone(deaf_fn=deaf_fn,
                                             transcriber=WhisperTranscriber(prompt=config.WHISPER_PROMPT))
                except Exception as e2:
                    print(f"[SYSTEM WARNING] faster-whisper unavailable too ({type(e2).__name__}: {e2})")
            print("[SYSTEM WARNING] using Vosk")
    from hardware.microphone import Microphone   # needs vosk + the I2S mic
    return Microphone(deaf_fn=deaf_fn)

def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="SightWise smart glasses")
    ap.add_argument("--source", default="picam",
                    help="picam (Pi camera, default), a webcam index such as 0, or a video file")
    ap.add_argument("--mode", default=config.MODE, choices=["indoor", "outdoor"],
                    help="detector model to start with (default from config.py)")
    ap.add_argument("--height", type=float, default=None,
                    help="camera height above the floor in metres (default config.CAMERA_HEIGHT_M)")
    ap.add_argument("--tilt", type=float, default=None,
                    help="camera tilt down in degrees (default config.CAMERA_TILT_DEG)")
    ap.add_argument("--no-reflex", action="store_true",
                    help="don't look for sw-reflex: play audio locally, use the Python safety monitor")
    ap.add_argument("--display", action="store_true",
                    help="show the camera picture with tracked boxes (laptop only)")
    ap.add_argument("--text-commands", action="store_true",
                    help="type commands instead of using the microphone (laptop testing)")
    ap.add_argument("--silent", "--mute", dest="silent", action="store_true",
                    help="log (and still synthesise) what would be said, but play no audio")
    ap.add_argument("--loop", action="store_true", help="replay a video file when it ends")
    ap.add_argument("--exit-at-end", action="store_true",
                    help="shut down when a video file ends (unattended laptop runs)")
    return ap.parse_args(argv)


class _Unavailable:
    """Stand-in for a module whose library is missing (e.g. Tesseract on a fresh laptop)."""

    def __init__(self, what):
        self.what = what

    def detect_and_describe(self, *a, **k):
        return f"{self.what} is not available on this device."

    def read(self, *a, **k):
        return None

    def get_response(self, *a, **k):
        return f"{self.what} is not available on this device."


def _optional(factory, what):
    """Build an optional module; on any error print why and return a polite stand-in."""
    try:
        return factory()
    except Exception as e:
        print(f"[SYSTEM WARNING] {what} unavailable: {type(e).__name__}: {e}")
        return _Unavailable(what)


def main(argv=None):
    args = parse_args(argv)

    print("=" * 50)
    print(f"{PROJECT_NAME} AI SYSTEM")
    print("=" * 50)

    # One Event tells every loop in this file to finish. SIGTERM (systemctl stop, shutdown button)
    # only sets it; the cleanup then runs in the normal `finally:` block below.
    stop_event = threading.Event()
    signal.signal(signal.SIGTERM, lambda signum, frame: stop_event.set())

    # ---- voice output first, so every other part can talk -------------------------------------
    sink, reflex = make_sink(use_reflex=not args.no_reflex, silent=args.silent)
    # Load the Piper voice now (about a second), so the first spoken answer doesn't wait for it.
    from modules.alerts import tts
    tts.load_voice()

    def speak(text, wait=False):
        """Say a reply. Catalog sentences play their clip; anything else is spoken live."""
        if not text:
            return
        print(f"\nSightWise: {text}")
        pid = phrases.id_for_text(text)
        if pid is not None:
            sink.say(pid, priority=2, ttl_ms=10000)
            if wait:
                time.sleep(wav_duration_s(config.CLIPS_DIR / f"{pid}.wav"))
        else:
            sink.say_text(text, priority=2, wait=wait)

    perception = None
    safety = None
    frame_logger = None
    nav_module = None
    gps = None
    mic = None
    source = None
    vision = VisionManager()
    vision.set_location_mode(args.mode)

    try:
        # ---- camera + perception thread ----------------------------------------------------------
        from modules.perception.engine import PerceptionEngine
        from modules.perception.sources import open_source
        try:
            source = open_source(args.source, loop=args.loop)
            ok = source.start()
        except Exception as e:
            print(f"[SYSTEM ERROR] Camera: {type(e).__name__}: {e}")
            ok = False
        if ok:
            perception = PerceptionEngine(source, sink, mode=args.mode,
                                          cam_height_m=args.height, tilt_deg=args.tilt)
            perception.start()
        else:
            source = None
            sink.say("sys_camera_unavailable", priority=1, ttl_ms=10000)

        # ---- range sensing: the reflex if present, else the Python safety monitor ----------------
        if reflex is not None:
            # sw-reflex beeps for obstacles and floor drops itself; we only keep the state for
            # "what is in front of me" and the log.
            if perception is not None:
                reflex.on_floor = perception.set_floor
                reflex.on_range = perception.set_range   # front ultrasonic -> real distance ahead
            if perception is not None and config.FRAME_LOG_ENABLED:
                # Frames next to the reflex's sensor CSVs (logs/current/frames/), for threshold tuning.
                from modules.perception.frame_log import FrameLogger
                frame_logger = FrameLogger()
                frame_logger.start()
                perception.on_frame = frame_logger.on_frame

            def on_beep(msg, frame_logger=frame_logger):
                print(f"[REFLEX] beep {msg}")
                from modules.alerts.speech_gate import GATE, BEEP_S
                GATE.note("", BEEP_S)             # don't let Vosk turn the beep into a word
                if frame_logger is not None:
                    frame_logger.on_beep(msg)     # also save what the camera saw at this beep
            reflex.on_beep = on_beep
        else:
            from modules.sensors.distance import SafetyMonitor
            safety = SafetyMonitor(
                # Route its warning through the sink as a priority-1 catalog clip, so it can't talk
                # over (or be talked over by) other speech. The sink's alert replaces its own beep.
                speak_fn=lambda _text: sink.say("sys_obstacle_front", priority=1, ttl_ms=1500),
                beep_fn=lambda: None,
            )
            safety.start()
            time.sleep(1.0)                    # the monitor exits at once if the sensor is missing
            if not safety.is_alive():
                print("[SYSTEM WARNING] No range sensor: camera alerts only")
                sink.say("sys_sensors_unavailable", priority=2, ttl_ms=10000)

        # ---- other modules (each optional, so a missing library can't stop the alerts) -----------
        from modules.currency.detector import CurrencyDetector
        currency_detector = _optional(CurrencyDetector, "Currency reading")

        def _ocr():
            from modules.ocr.reader import OCRReader
            return OCRReader()
        ocr_reader = _optional(_ocr, "Text reading")

        def nav_say(text):
            # Navigation messages carry a "[NAV] " prefix for the log; don't speak it.
            if text:
                speak(str(text).replace("[NAV] ", ""))

        try:
            from hardware.gps import GPSHandler
            from modules.outdoor.navigation import NavigationModule
            gps = GPSHandler(port="/dev/ttyS0", baudrate=9600)
            gps.initialize()
            nav_module = NavigationModule(gps_handler=gps, tts_callback=nav_say)
        except Exception as e:
            print(f"[SYSTEM WARNING] Navigation unavailable: {type(e).__name__}: {e}")

        router = CommandRouter(
            vision_manager=vision,
            camera=source,
            currency_detector=currency_detector,
            ocr_reader=ocr_reader,
            nav_module=nav_module,
            perception=perception,
            say_fn=nav_say,
        )
        llm = None
        if config.LLM_ENABLED:
            # General conversation (llama-server, systemd/sw-llm.service). Optional: if it is not
            # running, unknown speech gets "please say that again" as before.
            from core.llm import LocalLLM
            llm = LocalLLM()
            ok_llm = llm.available()
            print("[LLM] conversation model " + ("ready" if ok_llm else "not running (skipped)"))
            if ok_llm:                                # cache the system prompt: first answer ~10 s sooner
                threading.Thread(target=llm.warm_up, name="LLMWarmUp", daemon=True).start()
        # "safety off" / "safety on": the reflex's range-sensor beeps (always on at start-up).
        def safety_fn(on):
            if perception is not None:
                perception.speak_distances = on     # safety off: no distances in speech either
            return reflex.set_beeps(on) if reflex is not None else True
        assistant = Assistant(router, llm=llm, safety_fn=safety_fn,
                              speak_fn=lambda s: speak(s, wait=True))   # LLM answers streamed

        def _preload_currency():
            # First "what note is this" took 6.8 s (model load + first run). Load and warm it once now.
            try:
                import numpy as np
                with vision.currency_lock:
                    model = vision.load_currency_model()
                    if model is not None:
                        model.predict(np.zeros((224, 224, 3), dtype=np.uint8), verbose=False)
                        print("[CURRENCY] model loaded and warmed up")
            except Exception as e:
                print(f"[CURRENCY] preload failed: {type(e).__name__}: {e}")
        threading.Thread(target=_preload_currency, name="CurrencyPreload", daemon=True).start()
        if not config.SAFETY_AT_START:
            # Start with the distance-sensor beeps off (and no distances in speech) until "safety on".
            ok = safety_fn(False)
            print("[SYSTEM] Safety sensors OFF at start-up (config.SAFETY_AT_START); say 'safety on'"
                  + ("" if ok else " - FAILED to reach sw-reflex"))
        if sink.name == "reflex" and config.TTS_PREWARM:
            # Fill the TTS cache with the fixed replies in the background (lowest priority).
            from core.assistant import common_replies
            from modules.alerts import tts
            threading.Thread(target=tts.prewarm, args=(common_replies(),), name="TTSPrewarm",
                             daemon=True).start()

        # ---- command input -----------------------------------------------------------------------
        command_queue = queue.Queue()       # items: (source, text), source = "typed" or "voice"

        if args.text_commands:
            def input_thread():
                while not stop_event.is_set():
                    try:
                        line = input("\nYou: ").strip()
                    except (EOFError, KeyboardInterrupt):
                        return              # stdin closed: no more typed commands, system keeps running
                    if line:
                        command_queue.put(("typed", line))
            threading.Thread(target=input_thread, name="TypedInput", daemon=True).start()
        else:
            try:
                from modules.alerts.speech_gate import GATE
                mic = make_microphone(deaf_fn=GATE.is_deaf)   # deaf while SightWise talks (speaker setup)
                mic.start()

                def voice_thread():
                    while not stop_event.is_set():
                        text = mic.get_command(timeout=0.5)
                        if text:
                            command_queue.put(("voice", text))
                threading.Thread(target=voice_thread, name="Voice", daemon=True).start()
            except Exception as e:
                mic = None
                print(f"[SYSTEM WARNING] Microphone unavailable: {type(e).__name__}: {e}")

        # ---- ready ---------------------------------------------------------------------------------
        print("\n" + "=" * 50)
        print("SightWise is ready." + ("  Type a command." if args.text_commands else ""))
        print("=" * 50)
        speak(phrases.text("sys_ready"))
        speak(phrases.text(f"sys_mode_{args.mode}"))

        # ---- main loop -----------------------------------------------------------------------------
        if args.display:
            import cv2
        while not stop_event.is_set():
            if args.display and perception is not None:
                _show(cv2, perception)
            if args.exit_at_end and source is not None and getattr(source, "finished", False):
                time.sleep(2.0)                 # let the last alerts play
                print("\n[SYSTEM] Video finished.")
                break
            try:
                src, command = command_queue.get(timeout=0.03 if args.display else 0.2)
            except queue.Empty:
                continue

            if src == "typed" and command.lower() in EXIT_WORDS:
                print("\n[SYSTEM] Exit typed at the keyboard. Shutting down...")
                break

            if mic is not None:
                mic.pause()                     # don't let the mic hear our own answer
            try:
                reply = assistant.handle(src, command)
                speak(reply, wait=True)
            except Exception as e:
                print(f"\n[SYSTEM ERROR] Command failed: {e}")
                traceback.print_exc()
                speak(phrases.text("sys_error"), wait=True)
            finally:
                if mic is not None:
                    mic.resume()

    except KeyboardInterrupt:
        print("\n\n[SYSTEM] Interrupted by user.")

    finally:
        print("\n[SYSTEM] Releasing resources...")
        stop_event.set()
        if perception is not None:
            perception.stop()
        if frame_logger is not None:
            frame_logger.stop()
        if safety is not None:
            safety.stop()
        if nav_module is not None:
            nav_module.stop_navigation()
        if gps is not None and hasattr(gps, "stop"):
            gps.stop()
        if mic is not None:
            mic.stop()
        if source is not None:
            source.stop()
        vision.shutdown()
        if args.display:
            try:
                import cv2
                cv2.destroyAllWindows()
            except Exception:
                pass
        sink.close()
        if reflex is not None and hasattr(reflex, "close"):
            reflex.close()
        print("[SYSTEM] SightWise shut down.")
        print("=" * 50)


def _show(cv2, perception):
    """Draw the current tracks on the newest processed frame (laptop --display only)."""
    frame = perception.last_frame
    if frame is None:
        cv2.waitKey(1)
        return
    frame = frame.copy()
    tracks, _ = perception.snapshot()
    for s in tracks:
        x1, y1, x2, y2 = map(int, s["box"])
        d = f"{s['distance_m']:.1f}m" if s["distance_m"] is not None else "?"
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 200, 255), 2)
        cv2.putText(frame, f"#{s['id']} {s['cls']} {s['side']} {d}", (x1, max(15, y1 - 5)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 255), 1)
    cv2.imshow("SightWise", frame)
    cv2.waitKey(1)


if __name__ == "__main__":
    main()
