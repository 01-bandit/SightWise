import sys as _sys, pathlib as _pathlib
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[2]))  # repo root: lets `import core/hardware/...` work from here

from core.model_manager import VisionManager
from hardware.camera import CameraHandler
from modules.currency.detector import CurrencyDetector


def main():

    print("\n=== CURRENCY DETECTOR TEST ===")

    vision = VisionManager()
    camera = CameraHandler()
    detector = CurrencyDetector()

    try:

        # -----------------------------------------
        # 1. Load currency model
        # -----------------------------------------

        print("\n[1] Loading currency model...")

        model = vision.load_currency_model()

        if model is None:
            print("[ERROR] Currency model failed to load.")
            return

        # -----------------------------------------
        # 2. Start camera
        # -----------------------------------------

        print("\n[2] Starting camera...")

        if not camera.initialize():
            print("[ERROR] Camera failed to initialize.")
            return

        # -----------------------------------------
        # 3. Capture current frame
        # -----------------------------------------

        print("\n[3] Capturing frame...")

        frame = camera.get_frame()

        if frame is None:
            print("[ERROR] Failed to capture frame.")
            return

        print(
            f"[CAMERA] Frame captured: "
            f"{frame.shape[1]}x{frame.shape[0]}"
        )

        # -----------------------------------------
        # 4. Run currency recognition
        # -----------------------------------------

        print("\n[4] Running currency recognition...")
        print("Please hold the currency note in front of camera.")

        response = detector.detect_and_describe(
            frame,
            model
        )

        # -----------------------------------------
        # 5. Show final response
        # -----------------------------------------

        print("\n=== FINAL RESPONSE ===")
        print(response)

        print("\n=== TEST COMPLETE ===")

    except KeyboardInterrupt:

        print("\n[TEST] Interrupted.")

    finally:

        print("\n[SHUTDOWN] Releasing resources...")

        camera.release()
        vision.shutdown()

        print("[SHUTDOWN] Done.")


if __name__ == "__main__":
    main()
