from ultralytics import YOLO
from picamera2 import Picamera2
import cv2
import time

MODEL = "models/indoor/exports/indoor_v2a_416_fp16_ncnn_model"

camera = Picamera2()

# Maximum Camera V3 resolution
config = camera.create_preview_configuration(
    main={"size": (4608, 2592)}
)

camera.configure(config)

# Continuous autofocus + macro range for close objects
camera.set_controls({
    "AfMode": 2,
    "AfRange": 2
})

model = YOLO(MODEL, task="detect")

camera.start()
time.sleep(3)

print("SightWise Indoor Live Test")
print("Camera: 4608x2592")
print("Model: NCNN FP16 @ 416")
print("Press Q to quit")

try:
    while True:
        frame = camera.capture_array()

        start = time.perf_counter()

        results = model.predict(
            frame,
            imgsz=416,
            device="cpu",
            verbose=False
        )

        elapsed = (time.perf_counter() - start) * 1000

        annotated = results[0].plot()

        # Resize only for VNC display
        display = cv2.resize(annotated, (1280, 720))

        cv2.putText(
            display,
            f"Inference: {elapsed:.1f} ms",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            (0, 255, 0),
            2
        )

        cv2.imshow(
            "SightWise Indoor - NCNN FP16 416",
            display
        )

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    camera.stop()
    camera.close()
    cv2.destroyAllWindows()
    print("Test stopped.")
