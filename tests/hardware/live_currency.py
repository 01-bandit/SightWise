from picamera2 import Picamera2
from ultralytics import YOLO
import cv2
import time
import os

MODEL_PATH = "models/currency/best.pt"
SAVE_PATH = "data/images/live_currency.png"

model = YOLO(MODEL_PATH)

camera = Picamera2()

config = camera.create_preview_configuration(
    main={"size": (1280, 720)}
)

camera.configure(config)
camera.start()

time.sleep(2)

print("Live currency camera started.")
print("Press A to capture and predict.")
print("Press Q to quit.")

try:
    while True:
        frame = camera.capture_array()

        cv2.imshow("SightWise Currency Camera", frame)

        key = cv2.waitKey(1) & 0xFF

        if key == ord("a"):
            # Save current frame
            cv2.imwrite(SAVE_PATH, frame)

            # Predict
            start_time = time.perf_counter()

            results = model.predict(
                source=SAVE_PATH,
                verbose=False
            )

            elapsed = time.perf_counter() - start_time

            # Get top prediction
            result = results[0]
            top_class = result.probs.top1
            confidence = result.probs.top1conf.item()

            class_name = model.names[top_class]

            print(f"{class_name}, {elapsed:.3f}s")

        elif key == ord("q"):
            break

finally:
    camera.stop()
    camera.close()
    cv2.destroyAllWindows()
    print("Camera stopped.")
