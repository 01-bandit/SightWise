import sys as _sys, pathlib as _pathlib
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[2]))  # repo root: lets `import core/hardware/...` work from here

import cv2

from hardware.camera import CameraHandler
from modules.ocr.reader import OCRReader


def main():

    print("\n=== OCR LIVE TEST ===")

    camera = CameraHandler()
    ocr = OCRReader()

    try:

        # -----------------------------------------
        # 1. Start camera
        # -----------------------------------------

        print("\n[1] Starting camera...")

        if not camera.initialize():
            print("[ERROR] Camera failed to initialize.")
            return

        print("\n=== LIVE OCR CAMERA ===")
        print("Press A to capture the current frame.")
        print("Press Q to quit.")

        while True:

            # -------------------------------------
            # Get current camera frame
            # -------------------------------------

            frame = camera.get_frame_for_display(
                max_width=1280
            )

            if frame is None:
                continue

            # -------------------------------------
            # Display live camera
            # -------------------------------------

            cv2.imshow(
                "SightWise OCR Camera",
                frame
            )

            key = cv2.waitKey(1) & 0xFF

            # -------------------------------------
            # CAPTURE FRAME
            # -------------------------------------

            if key == ord("a") or key == ord("A"):

                print("\n================================")
                print("[OCR] Capturing current frame...")
                print("================================")

                # Capture a fresh full-resolution frame
                captured_frame = camera.get_frame()

                if captured_frame is None:
                    print("[OCR ERROR] Failed to capture frame.")
                    continue

                print(
                    f"[OCR] Captured: "
                    f"{captured_frame.shape[1]}x"
                    f"{captured_frame.shape[0]}"
                )

                # ---------------------------------
                # Run OCR
                # ---------------------------------

                text = ocr.read(
                    captured_frame
                )

                print("\n=== OCR RESULT ===")

                if text:

                    print(text)

                    print("\nTTS response:")
                    print(
                        ocr.get_response(text)
                    )

                else:

                    print(
                        "No readable text detected."
                    )

                print(
                    "\nPress A to scan again "
                    "or Q to quit."
                )

            # -------------------------------------
            # QUIT
            # -------------------------------------

            elif key == ord("q") or key == ord("Q"):

                break

    except KeyboardInterrupt:

        print("\n[TEST] Interrupted.")

    finally:

        print("\n[SHUTDOWN] Releasing camera...")

        camera.release()

        cv2.destroyAllWindows()

        print("[SHUTDOWN] Done.")


if __name__ == "__main__":
    main()
