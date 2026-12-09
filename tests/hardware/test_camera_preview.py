import sys as _sys, pathlib as _pathlib
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[2]))  # repo root: lets `import core/hardware/...` work from here

from hardware.camera import CameraHandler
import cv2


def main():

    camera = CameraHandler()

    try:

        if not camera.initialize():
            print("[ERROR] Camera failed to initialize.")
            return

        print("\n=== CAMERA PREVIEW ===")
        print("Press Q to quit.")

        while True:

            frame = camera.get_frame_for_display(
                max_width=1280
            )

            if frame is None:
                print("[ERROR] Failed to capture frame.")
                break

            cv2.imshow("SightWise Camera", frame)

            key = cv2.waitKey(1) & 0xFF

            if key == ord("q"):
                break

    except KeyboardInterrupt:

        print("\n[TEST] Interrupted.")

    finally:

        camera.release()
        cv2.destroyAllWindows()

        print("[TEST] Camera preview closed.")


if __name__ == "__main__":
    main()
