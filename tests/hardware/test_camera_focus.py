from picamera2 import Picamera2
from libcamera import controls
import cv2
import time

camera = Picamera2()

config = camera.create_preview_configuration(
    main={"size": (4608, 2592)}
)

camera.configure(config)
camera.start()

time.sleep(2)

camera.set_controls({
    "AfMode": controls.AfModeEnum.Continuous,
    "AfRange": controls.AfRangeEnum.Macro
})

print("Camera resolution: 4608x2592")
print("Autofocus: Continuous + Macro")
print("Press Q to quit.")

try:
    while True:
        frame = camera.capture_array()

        display = cv2.resize(frame, (1280, 720))

        cv2.imshow("SightWise Camera Focus Test", display)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    camera.stop()
    camera.close()
    cv2.destroyAllWindows()
    print("Camera stopped.")
