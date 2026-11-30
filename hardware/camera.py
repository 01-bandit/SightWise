from picamera2 import Picamera2
import cv2
import time


class CameraHandler:
    """
    Raspberry Pi Camera Module V3 handler.

    The camera stays active, but inference is NOT continuous.
    Other modules can request the latest frame when needed.
    """

    def __init__(self):
        self.camera = None
        self.is_running = False

        # Full camera resolution
        self.width = 4608
        self.height = 2592

    def initialize(self):
        """Initialize and start the Pi Camera."""

        if self.is_running:
            print("[CAMERA] Camera already running.")
            return True

        try:
            print("[CAMERA] Initializing Pi Camera V3...")

            self.camera = Picamera2()

            config = self.camera.create_preview_configuration(
                main={
                    "size": (self.width, self.height),
                    "format": "RGB888"
                }
            )

            self.camera.configure(config)

            # Continuous autofocus
            self.camera.set_controls({
                "AfMode": 2,
                "AfRange": 2
            })

            self.camera.start()

            # Give the camera a moment to stabilize
            time.sleep(2)

            self.is_running = True

            print(
                f"[CAMERA] Camera started: "
                f"{self.width}x{self.height}"
            )

            return True

        except Exception as e:
            print(f"[CAMERA ERROR] Failed to initialize camera:")
            print(e)

            self.camera = None
            self.is_running = False

            return False

    def get_frame(self):
        """
        Capture the current camera frame.

        Returns:
            OpenCV BGR frame or None
        """

        if not self.is_running or self.camera is None:
            print("[CAMERA] Camera is not running.")
            return None

        try:
            frame = self.camera.capture_array()

            # Picamera2 gives RGB888.
            # OpenCV / YOLO expect BGR.
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)

            return frame

        except Exception as e:
            print(f"[CAMERA ERROR] Failed to capture frame:")
            print(e)
            return None

    def get_frame_for_display(self, max_width=1280):
        """
        Capture a frame and resize it for VNC/display.

        This does NOT change the actual camera resolution.
        """

        frame = self.get_frame()

        if frame is None:
            return None

        height, width = frame.shape[:2]

        if width > max_width:
            scale = max_width / width

            new_width = int(width * scale)
            new_height = int(height * scale)

            frame = cv2.resize(
                frame,
                (new_width, new_height),
                interpolation=cv2.INTER_AREA
            )

        return frame

    def release(self):
        """Stop and release the camera."""

        if self.camera is not None:

            try:
                self.camera.stop()
            except Exception:
                pass

            try:
                self.camera.close()
            except Exception:
                pass

        self.camera = None
        self.is_running = False

        print("[CAMERA] Camera released.")

    def __del__(self):
        self.release()
