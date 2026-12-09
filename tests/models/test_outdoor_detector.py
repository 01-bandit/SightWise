import sys as _sys, pathlib as _pathlib
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[2]))  # repo root: lets `import core/hardware/...` work from here

from core.model_manager import VisionManager
from hardware.camera import CameraHandler
from modules.outdoor.detector import OutdoorDetector


def main():

    print("\n=== OUTDOOR DETECTOR TEST ===")

    vision = VisionManager()
    camera = CameraHandler()
    detector = OutdoorDetector()

    try:
        # -----------------------------------------
        # 1. Set outdoor mode
        # -----------------------------------------

        print("\n[1] Setting outdoor mode...")

        vision.set_location_mode("outdoor")

        # -----------------------------------------
        # 2. Load outdoor model
        # -----------------------------------------

        print("\n[2] Loading outdoor model...")

        model = vision.load_detection_model()

        if model is None:
            print("[ERROR] Outdoor model failed to load.")
            return

        # -----------------------------------------
        # 3. Start camera
        # -----------------------------------------

        print("\n[3] Starting camera...")

        if not camera.initialize():
            print("[ERROR] Camera failed to initialize.")
            return

        # -----------------------------------------
        # 4. Capture current frame
        # -----------------------------------------

        print("\n[4] Capturing frame...")

        frame = camera.get_frame()

        if frame is None:
            print("[ERROR] Failed to capture frame.")
            return

        print(
            f"[CAMERA] Frame captured: "
            f"{frame.shape[1]}x{frame.shape[0]}"
        )

        # -----------------------------------------
        # 5. Run outdoor detection
        # -----------------------------------------

        print("\n[5] Running outdoor detection...")
        print("Please wait...")

        descriptions = detector.detect_and_describe(
            frame,
            model
        )

        # -----------------------------------------
        # 6. Show results
        # -----------------------------------------

        print("\n=== DETECTION RESULTS ===")

        if descriptions:
            for item in descriptions:
                print(f"- {item}")

            print("\nTTS response:")
            print(detector.get_summary(descriptions))

        else:
            print("No objects detected.")

        print("\n=== TEST COMPLETE ===")

    except KeyboardInterrupt:

        print("\n[TEST] Interrupted by user.")

    finally:

        print("\n[SHUTDOWN] Releasing resources...")

        camera.release()
        vision.shutdown()

        print("[SHUTDOWN] Done.")


if __name__ == "__main__":
    main()
