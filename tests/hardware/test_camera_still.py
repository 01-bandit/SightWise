import sys as _sys, pathlib as _pathlib
_sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[2]))  # repo root: lets `import core/hardware/...` work from here

from hardware.camera import SightWiseCamera


camera = SightWiseCamera()

try:
    camera.start()
    camera.capture("data/images/test.jpg")
finally:
    camera.stop()

print("Camera test completed.")
