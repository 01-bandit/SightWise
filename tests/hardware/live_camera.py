from picamera2 import Picamera2
import cv2
import time

camera = Picamera2()

config = camera.create_preview_configuration(
    main={"size": (1280, 720)}
)

camera.configure(config)
camera.start()

time.sleep(2)

print("Live camera started. Press Q to quit.")

try:
    while True:
        frame = camera.capture_array()

        cv2.imshow("SightWise Live Camera", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    camera.stop()
    camera.close()
    cv2.destroyAllWindows()
    print("Camera stopped.")
