import sys as _sys, pathlib as _pathlib
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[2]))  # repo root: lets `import core/hardware/...` work from here

import cv2

from core.model_manager import VisionManager
from hardware.camera import CameraHandler
from modules.indoor.detector import IndoorDetector


def main():

    print("\n=== INDOOR LIVE DETECTION TEST ===")

    vision = VisionManager()
    camera = CameraHandler()
    detector = IndoorDetector()

    try:

        # -----------------------------------------
        # 1. Set indoor mode
        # -----------------------------------------

        vision.set_location_mode("indoor")

        # -----------------------------------------
        # 2. Load indoor model
        # -----------------------------------------

        model = vision.load_detection_model()

        if model is None:
            print("[ERROR] Failed to load indoor model.")
            return

        # -----------------------------------------
        # 3. Start camera
        # -----------------------------------------

        if not camera.initialize():
            print("[ERROR] Failed to start camera.")
            return

        print("\nLive indoor detection started.")
        print("Press Q to quit.")

        while True:

            # Capture current frame
            frame = camera.get_frame_for_display(
                max_width=1280
            )

            if frame is None:
                continue

            # -------------------------------------
            # Run YOLO
            # -------------------------------------

            results = model(
                frame,
                conf=0.35,
                verbose=False
            )

            # -------------------------------------
            # Draw bounding boxes
            # -------------------------------------

            if results:

                result = results[0]

                if result.boxes is not None:

                    for box in result.boxes:

                        x1, y1, x2, y2 = map(
                            int,
                            box.xyxy[0].tolist()
                        )

                        confidence = float(box.conf[0])

                        class_id = int(box.cls[0])

                        class_name = result.names[class_id]

                        label = (
                            f"{class_name} "
                            f"{confidence:.2f}"
                        )

                        # Bounding box
                        cv2.rectangle(
                            frame,
                            (x1, y1),
                            (x2, y2),
                            (0, 255, 0),
                            2
                        )

                        # Label background
                        cv2.rectangle(
                            frame,
                            (x1, y1 - 30),
                            (x1 + 180, y1),
                            (0, 255, 0),
                            -1
                        )

                        # Label text
                        cv2.putText(
                            frame,
                            label,
                            (x1 + 5, y1 - 8),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.6,
                            (0, 0, 0),
                            2
                        )

            # -------------------------------------
            # Display
            # -------------------------------------

            cv2.imshow(
                "SightWise Indoor Detection",
                frame
            )

            key = cv2.waitKey(1) & 0xFF

            if key == ord("q"):
                break

    except KeyboardInterrupt:

        print("\n[TEST] Interrupted.")

    finally:

        camera.release()
        vision.shutdown()
        cv2.destroyAllWindows()

        print("[TEST] Finished.")


if __name__ == "__main__":
    main()
