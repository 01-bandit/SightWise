import gc
import threading
from pathlib import Path

from ultralytics import YOLO


class VisionManager:
    """
    Central manager for all SightWise vision capabilities.

    Location mode:
        outdoor / indoor

    Vision tasks:
        detection / currency / ocr

    Only one YOLO model is kept loaded at a time.
    OCR uses Tesseract separately and does not require a model.
    """

    MODELS = {
        "outdoor": "models/outdoor/exports/outdoor_512_fp32_ncnn_model",
        "indoor": "models/indoor/exports/indoor_v2a_416_fp16_ncnn_model",
        "currency": "models/currency/best.pt",
    }

    def __init__(self):
        # Start-up preload (main.py) and a "what note is this" request must not load or run the
        # currency model at the same time (ultralytics is not thread-safe). Held for load + predict.
        self.currency_lock = threading.RLock()
        self.model = None

        # Current indoor/outdoor mode
        self.location_mode = None

        # Current vision task
        self.active_task = None

    # ---------------------------------------------------------
    # LOCATION MODE
    # ---------------------------------------------------------

    def set_location_mode(self, mode):
        """
        Set the user's indoor/outdoor mode.

        Does not immediately load a model.
        """

        mode = mode.lower().strip()

        if mode not in ("indoor", "outdoor"):
            print(f"[VISION] Invalid location mode: {mode}")
            return False

        self.location_mode = mode

        print(f"[VISION] Location mode set to: {mode}")

        return True

    def get_location_mode(self):
        return self.location_mode

    # ---------------------------------------------------------
    # MODEL LOADING
    # ---------------------------------------------------------

    def load_model(self, model_name):
        """
        Load one YOLO model.

        Automatically unloads any currently loaded model first.
        """

        model_name = model_name.lower().strip()

        if model_name not in self.MODELS:
            print(f"[VISION] Unknown model: {model_name}")
            return None

        # The currency classifier is kept loaded once it has been loaded (2026-12-10): reloading it
        # after every OCR request cost ~5 s on the first "what note is this".
        if model_name == "currency" and getattr(self, "_currency", None) is not None:
            return self._currency

        # If this model is already loaded, reuse it.
        if self.active_task == model_name and self.model is not None:
            print(f"[VISION] {model_name} model already loaded.")
            return self.model

        # Unload any previous model.
        self.unload_model()

        model_path = Path(self.MODELS[model_name])

        if not model_path.exists():
            print(f"[VISION ERROR] Model not found:")
            print(model_path)
            return None

        try:
            print(f"[VISION] Loading {model_name} model...")
            print(f"[VISION] Path: {model_path}")

            from modules.perception.detector import cap_ncnn_threads
            cap_ncnn_threads()
            self.model = YOLO(
                str(model_path),
                task="detect" if model_name != "currency" else "classify"
            )

            self.active_task = model_name
            if model_name == "currency":
                self._currency = self.model

            print(f"[VISION] {model_name} model loaded successfully.")

            return self.model

        except Exception as e:

            print(f"[VISION ERROR] Failed to load {model_name}:")
            print(e)

            self.model = None
            self.active_task = None

            return None

    # ---------------------------------------------------------
    # DETECTION
    # ---------------------------------------------------------

    def load_detection_model(self):
        """
        Load the detection model corresponding to
        the current indoor/outdoor mode.
        """

        if self.location_mode is None:
            print("[VISION] Location mode has not been set.")
            return None

        return self.load_model(self.location_mode)

    # ---------------------------------------------------------
    # CURRENCY
    # ---------------------------------------------------------

    def load_currency_model(self):
        """
        Load the existing currency model.

        Currency model is kept completely separate from
        indoor/outdoor detection logic.
        """

        return self.load_model("currency")

    # ---------------------------------------------------------
    # OCR
    # ---------------------------------------------------------

    def prepare_ocr(self):
        """
        Prepare SightWise for OCR.

        OCR does not require a YOLO model, so any currently
        loaded YOLO model is released.
        """

        self.unload_model()

        self.active_task = "ocr"

        print("[VISION] OCR mode active.")
        print("[VISION] No YOLO model loaded.")

        return True

    # ---------------------------------------------------------
    # GENERAL
    # ---------------------------------------------------------

    def get_current_model(self):
        return self.model

    def get_active_task(self):
        return self.active_task

    def is_model_loaded(self):
        return self.model is not None

    # ---------------------------------------------------------
    # UNLOAD
    # ---------------------------------------------------------

    def unload_model(self):

        if self.model is not None:

            print(
                f"[VISION] Unloading "
                f"{self.active_task} model..."
            )

            del self.model
            self.model = None

            gc.collect()

        if self.active_task != "ocr":
            self.active_task = None

        print("[VISION] No YOLO model loaded.")

    def shutdown(self):
        """Release all vision resources."""

        self.unload_model()

        self.location_mode = None
        self.active_task = None

        print("[VISION] Vision manager shut down.")
