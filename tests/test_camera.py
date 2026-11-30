from hardware.camera import SightWiseCamera


camera = SightWiseCamera()

try:
    camera.start()
    camera.capture("data/images/test.jpg")
finally:
    camera.stop()

print("Camera test completed.")
