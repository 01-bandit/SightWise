from collections import defaultdict


class IndoorDetector:
    """
    Indoor object detection and scene description.

    VisionManager is responsible for loading/unloading
    the actual YOLO model. This class only performs
    detection on a supplied frame.
    """

    def __init__(self, confidence=0.35):
        self.confidence = confidence

    # ---------------------------------------------------------
    # POSITION
    # ---------------------------------------------------------

    def get_frame_position(self, x_center, frame_width):
        """
        Divide the camera view into left, center and right.
        """

        if x_center < frame_width / 3:
            return "left"

        elif x_center < (frame_width * 2) / 3:
            return "center"

        return "right"

    # ---------------------------------------------------------
    # DISTANCE
    # ---------------------------------------------------------

    def get_distance_category(self, box_height, frame_height):
        """
        Estimate object distance using bounding-box height.
        """

        if frame_height <= 0:
            return "far"

        height_ratio = box_height / frame_height

        if height_ratio > 0.40:
            return "very close"

        elif height_ratio > 0.25:
            return "close"

        elif height_ratio > 0.10:
            return "normal distance"

        else:
            return "far"

    # ---------------------------------------------------------
    # DETECTION
    # ---------------------------------------------------------

    def detect_and_describe(self, frame, model):
        """
        Run indoor detection on one camera frame.

        Args:
            frame: OpenCV BGR image
            model: Loaded indoor YOLO model from VisionManager

        Returns:
            List of human-readable descriptions.
        """

        if frame is None:
            print("[INDOOR] No frame received.")
            return []

        if model is None:
            print("[INDOOR] No model supplied.")
            return []

        try:

            frame_height, frame_width = frame.shape[:2]

            # Run YOLO inference
            results = model(
                frame,
                conf=self.confidence,
                verbose=False
            )

            if not results:
                return []

            result = results[0]

            if result.boxes is None or len(result.boxes) == 0:
                return []

            grouped = defaultdict(int)

            # -------------------------------------------------
            # PROCESS DETECTIONS
            # -------------------------------------------------

            for box in result.boxes:

                class_id = int(box.cls[0])

                class_name = result.names[class_id]

                x1, y1, x2, y2 = box.xyxy[0].tolist()

                x_center = (x1 + x2) / 2

                box_height = y2 - y1

                position = self.get_frame_position(
                    x_center,
                    frame_width
                )

                distance = self.get_distance_category(
                    box_height,
                    frame_height
                )

                key = (
                    class_name,
                    position,
                    distance
                )

                grouped[key] += 1

            # -------------------------------------------------
            # CREATE DESCRIPTIONS
            # -------------------------------------------------

            descriptions = []

            for (class_name, position, distance), count in grouped.items():

                if count == 1:

                    description = (
                        f"{class_name} on {position}, "
                        f"{distance}"
                    )

                else:

                    description = (
                        f"{count} {class_name}s on {position}, "
                        f"{distance}"
                    )

                descriptions.append(description)

            return descriptions

        except Exception as e:

            print("[INDOOR ERROR] Detection failed:")
            print(e)

            return []

    # ---------------------------------------------------------
    # TTS SUMMARY
    # ---------------------------------------------------------

    def get_summary(self, descriptions):
        """
        Convert detection descriptions into a natural
        sentence suitable for TTS.
        """

        if not descriptions:
            return "I cannot see any objects clearly."

        if len(descriptions) == 1:
            return f"I can see {descriptions[0]}."

        return "I can see " + ", ".join(descriptions) + "."
