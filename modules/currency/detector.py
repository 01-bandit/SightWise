from pathlib import Path

import config


class CurrencyDetector:
    """
    Currency note recognition.

    The actual currency YOLO classification model is managed
    by VisionManager. This class only performs prediction
    and converts the result into a user-friendly response.
    """

    def __init__(self, confidence=0.85):
        self.confidence = confidence

    # ---------------------------------------------------------
    # DETECTION
    # ---------------------------------------------------------

    def detect(self, frame, model):
        """
        Identify the currency note in a single camera frame.

        Args:
            frame: OpenCV BGR image
            model: Currency classification model

        Returns:
            tuple: (class_name, confidence)
            or (None, 0.0) if detection fails.
        """

        if frame is None:
            print("[CURRENCY] No frame received.")
            return None, 0.0

        if model is None:
            print("[CURRENCY] No model supplied.")
            return None, 0.0

        try:

            results = model(
                frame,
                verbose=False
            )

            if not results:
                print("[CURRENCY] No prediction returned.")
                return None, 0.0

            result = results[0]

            if result.probs is None:
                print("[CURRENCY] Model returned no classification.")
                return None, 0.0

            # Top prediction
            top_index = int(result.probs.top1)

            class_name = result.names[top_index]

            confidence = float(
                result.probs.data[top_index]
            )

            return class_name, confidence

        except Exception as e:

            print("[CURRENCY ERROR] Prediction failed:")
            print(e)

            return None, 0.0

    # ---------------------------------------------------------
    # RESPONSE
    # ---------------------------------------------------------

    def format_response(self, class_name, confidence):
        """
        Convert model prediction into a natural response.
        """

        if class_name is None:
            return "Unable to identify the currency note."

        parts = class_name.split("_")

        if len(parts) != 2:
            return f"Identified as {class_name}."

        denomination, side = parts

        if confidence >= self.confidence:

            return (
                f"You are holding a {denomination} "
                f"rupee note, {side} side."
            )

        # 2026-12-10 (user): never a "not confident" answer. Below the threshold the model's best guess
        # is still said, just without the side; below CURRENCY_MIN_CONF there is no note in the picture.
        if confidence < config.CURRENCY_MIN_CONF:
            return "I can't see a note clearly, hold it closer."
        return f"This is a {denomination} rupee note."

    # ---------------------------------------------------------
    # COMPLETE PIPELINE
    # ---------------------------------------------------------

    def detect_and_describe(self, frame, model):
        """
        Run currency recognition and return a spoken response.
        """

        class_name, confidence = self.detect(
            frame,
            model
        )

        response = self.format_response(
            class_name,
            confidence
        )

        print(
            f"[CURRENCY] Prediction: "
            f"{class_name} "
            f"({confidence:.2f})"
        )

        print(f"[CURRENCY] Response: {response}")

        return response
