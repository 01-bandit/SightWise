from picamera2 import Picamera2
from libcamera import controls
import cv2
import pytesseract
import time

camera = Picamera2()

# Use a normal preview resolution
preview_config = camera.create_preview_configuration(
    main={"size": (1280, 720)}
)

camera.configure(preview_config)
camera.start()

time.sleep(2)

camera.set_controls({
    "AfMode": controls.AfModeEnum.Continuous,
    "AfRange": controls.AfRangeEnum.Macro
})

print("=" * 50)
print("SightWise OCR Test")
print("=" * 50)
print("Preview: 1280x720")
print("Autofocus: Continuous + Macro")
print()
print("Press A to capture high-resolution OCR image.")
print("Press Q to quit.")
print()

try:

    while True:

        frame = camera.capture_array()

        cv2.imshow(
            "SightWise OCR Camera",
            frame
        )

        key = cv2.waitKey(1) & 0xFF

        if key == ord("a"):

            print("\nCapturing high-resolution image...")

            start = time.perf_counter()

            # Switch camera to high-resolution still mode
            still_config = camera.create_still_configuration(
                main={"size": (4608, 2592)}
            )

            camera.switch_mode_and_capture_file(
                still_config,
                "data/images/ocr_test.jpg"
            )

            image = cv2.imread(
                "data/images/ocr_test.jpg"
            )

            if image is None:
                print("Failed to load captured image.")
                continue

            print(
                f"Captured: {image.shape[1]}x{image.shape[0]}"
            )

            text = pytesseract.image_to_string(
                image,
                config="--oem 3 --psm 6",
                lang="eng"
            )

            elapsed = time.perf_counter() - start

            print("-" * 50)
            print("Detected text:")

            if text.strip():
                print(text.strip())
            else:
                print("No readable text detected.")

            print("-" * 50)
            print(f"Total time: {elapsed:.2f} seconds")
            print("Saved: data/images/ocr_test.jpg")

        elif key == ord("q"):
            break

finally:

    camera.stop()
    camera.close()
    cv2.destroyAllWindows()

    print("Camera stopped.")
