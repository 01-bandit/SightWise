import cv2
import os
import signal
import time
import threading
import queue
import traceback

from config import PROJECT_NAME

from core.model_manager import VisionManager
from core.command_router import CommandRouter
from core.conversation import (
    find_response,
    is_farewell,
    normalize,
    remember_reply
)

from hardware.camera import CameraHandler
from hardware.microphone import Microphone
from hardware.gps import GPSHandler
from hardware.speaker import Speaker
from modules.sensors.distance import SafetyMonitor

from modules.outdoor.detector import OutdoorDetector
from modules.indoor.detector import IndoorDetector
from modules.currency.detector import CurrencyDetector
from modules.ocr.reader import OCRReader
from modules.outdoor.navigation import NavigationModule


EXIT_WORDS = ["exit", "quit", "shutdown"]

# No display attached (e.g. started at boot): skip the camera window.
HEADLESS = not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))

GREETING = "Hello SightWise, how can I help you today?"

REPEAT_REPLY = "Please say that again."

UNKNOWN_COMMAND_REPLY = (
    "I do not understand that command. "
    "Please say outside, inside, scan, "
    "read text, or identify currency."
)


def process_command(source, command, router):
    """
    Decide how to answer one command.
    """
    command = normalize(command)

    # BLOCKING RULE: If navigating, ignore everything except stop navigation
    if router.nav_module and router.nav_module.is_navigating:
        if "stop navigation" in command or "cancel navigation" in command:
            reply = router.nav_module.stop_navigation()
            remember_reply(reply)
            return reply
        else:
            # Silence all other voice/typed commands during navigation
            print(f"[{source.upper()}] Ignored during active navigation: {command}")
            return None

    # Standard routing logic when not navigating
    if router.can_handle(command):
        reply = router.route(command)
        remember_reply(reply)
        return reply

    reply = find_response(command)

    if reply:
        print(f"\n[COMMAND] {command}")
        remember_reply(reply)
        return reply

    if source == "typed":
        return UNKNOWN_COMMAND_REPLY

    print(f"\n[VOICE] Not understood: {command}")

    return REPEAT_REPLY


def main():

    print("=" * 50)
    print(f"{PROJECT_NAME} AI SYSTEM")
    print("=" * 50)

    # ==========================================
    # INITIALIZE COMPONENTS
    # ==========================================

    print("\n[SYSTEM] Initializing SightWise...")

    def _on_sigterm(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _on_sigterm)

    # Speaker first, so everything else can use it.
    speaker = Speaker()

    # Safety system: runs all the time, independent of commands.
    safety = SafetyMonitor()
    safety.start()

    vision = VisionManager()
    camera = CameraHandler()

    outdoor_detector = OutdoorDetector()
    indoor_detector = IndoorDetector()
    currency_detector = CurrencyDetector()
    ocr_reader = OCRReader()

    # Hardware & Navigation Module setup
    gps = GPSHandler(port="/dev/ttyS0", baudrate=9600)
    gps.initialize()

    # Navigation messages are printed AND spoken.
    def nav_say(text):
        if not text:
            return
        print(f"\nSightWise: {text}")
        speaker.speak(text)

    nav_module = NavigationModule(gps_handler=gps, tts_callback=nav_say)

    # ==========================================
    # START CAMERA
    # ==========================================

    print("\n[SYSTEM] Starting camera...")

    if not camera.initialize():
        print("[SYSTEM ERROR] Camera failed to initialize.")
        speaker.speak("Camera failed to start.", wait=True)
        speaker.stop()
        return

    # ==========================================
    # CREATE COMMAND ROUTER
    # ==========================================

    router = CommandRouter(
        vision_manager=vision,
        camera=camera,
        outdoor_detector=outdoor_detector,
        indoor_detector=indoor_detector,
        currency_detector=currency_detector,
        ocr_reader=ocr_reader,
        nav_module=nav_module
    )

    # ==========================================
    # START MICROPHONE (VOICE COMMANDS)
    # ==========================================

    print("\n[SYSTEM] Starting microphone...")

    mic = None

    try:
        mic = Microphone()
        mic.start()

    except Exception as e:
        print(f"[SYSTEM WARNING] Microphone unavailable: {e}")
        print("[SYSTEM] Continuing with typed commands only.")
        mic = None

    # ==========================================
    # COMMAND QUEUE
    # Each item is (source, text)
    # source is "typed" or "voice"
    # ==========================================

    command_queue = queue.Queue()
    stop_event = threading.Event()

    def input_thread():

        while True:

            try:
                command = input("\nYou: ").strip()

                if command:
                    command_queue.put(("typed", command))

                if command.lower() in EXIT_WORDS:
                    break

            except EOFError:
                break

            except KeyboardInterrupt:
                break

    def voice_thread():

        while not stop_event.is_set():

            text = mic.get_command(timeout=0.5)

            if text:
                command_queue.put(("voice", text))

    # Start terminal input in background.
    threading.Thread(
        target=input_thread,
        daemon=True
    ).start()

    # Start voice input in background.
    if mic is not None:
        threading.Thread(
            target=voice_thread,
            daemon=True
        ).start()

    # ==========================================
    # SYSTEM READY
    # ==========================================

    print("\n" + "=" * 50)
    print("SightWise is ready.")
    print("=" * 50)

    print("\nSpeak or type a command:")
    print("  I am outside")
    print("  I am inside")
    print("  Scan what is in front of me")
    print("  Read text")
    print("  Tell me what currency note this is")
    print("  Where am I / Navigate to [destination]")
    print("  Hello / What time is it")

    print("\nQ in the camera window = shutdown")
    print(f"\n{GREETING}")

    # Speak the greeting with the mic paused so it
    # doesn't hear SightWise's own voice.
    if mic is not None:
        mic.pause()
    speaker.speak(GREETING, wait=True)
    if mic is not None:
        mic.resume()

    # ==========================================
    # LIVE CAMERA LOOP
    # ==========================================

    try:

        while True:

            # --------------------------------------
            # GET LIVE CAMERA FRAME
            # --------------------------------------

            frame = camera.get_frame_for_display(
                max_width=1280
            )

            if frame is None:
                time.sleep(0.01)
                continue

            # --------------------------------------
            # DISPLAY LIVE CAMERA
            # --------------------------------------

            if not HEADLESS:
                cv2.imshow("SightWise Live Camera", frame)
            else:
                time.sleep(0.03)

            # Keep OpenCV window responsive.
            key = (cv2.waitKey(1) & 0xFF) if not HEADLESS else -1

            if key == ord("q") or key == ord("Q"):

                print(
                    "\n[SYSTEM] "
                    "Q pressed. Shutting down..."
                )

                break

            # --------------------------------------
            # CHECK FOR COMMAND
            # --------------------------------------

            if not command_queue.empty():

                source, command = command_queue.get()

                # Only typed exit words shut down the system,
                # so background talking can never turn it off.
                if source == "typed" and command.lower() in EXIT_WORDS:

                    print(
                        "\n[SYSTEM] "
                        "Shutting down SightWise..."
                    )

                    break

                # ----------------------------------
                # PROCESS COMMAND
                # Microphone stays paused until the
                # reply has been fully spoken.
                # ----------------------------------

                if mic is not None:
                    mic.pause()

                try:
                    reply = process_command(
                        source,
                        command,
                        router
                    )

                    if reply:
                        print(f"\nSightWise: {reply}")
                        speaker.speak(reply, wait=True)

                except Exception as e:
                    print(f"\n[SYSTEM ERROR] Command failed: {e}")
                    traceback.print_exc()
                    reply = "Sorry, something went wrong."
                    print(f"\nSightWise: {reply}")
                    speaker.speak(reply, wait=True)

                finally:
                    if mic is not None:
                        mic.resume()

                # Saying goodbye closes SightWise.
                if is_farewell(command):

                    print(
                        "\n[SYSTEM] "
                        "Goodbye said. Shutting down..."
                    )

                    break

    except KeyboardInterrupt:

        print(
            "\n\n[SYSTEM] "
            "Interrupted by user."
        )

    finally:

        print(
            "\n[SYSTEM] "
            "Releasing resources..."
        )

        stop_event.set()
        safety.stop()

        # Stop navigation thread if running
        nav_module.stop_navigation()

        if mic is not None:
            mic.stop()

        camera.release()
        vision.shutdown()

        if not HEADLESS:
            cv2.destroyAllWindows()

        speaker.stop()

        print(
            "[SYSTEM] SightWise shut down."
        )

        print("=" * 50)


if __name__ == "__main__":
    main()