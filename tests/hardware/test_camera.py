import sys as _sys, pathlib as _pathlib
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[2]))  # repo root: lets `import core/hardware/...` work from here

import cv2

from hardware.camera import CameraHandler


def main():

    camera = CameraHandler()

    print("\n=== CAMERA TEST ===")

    if not camera.initialize():
        print("Camera initialization FAILED")
        return

    print("Camera initialization OK")

    print("\nCapturing frame...")

    frame = camera.get_frame()

    if frame is None:
        print("Frame capture FAILED")
        camera.release()
        return

    print("Frame capture OK")
    print(f"Frame shape: {frame.shape}")

    display_frame = camera.get_frame_for_display()

    if display_frame is not None:

        print("\nOpening camera preview.")
        print("Press Q to close.")

        while True:

            cv2.imshow("SightWise Camera Test", display_frame)

            key = cv2.waitKey(1) & 0xFF

            if key == ord("q"):
                break

    cv2.destroyAllWindows()

    camera.release()

    print("\n=== CAMERA TEST COMPLETE ===")


if __name__ == "__main__":
    main()
