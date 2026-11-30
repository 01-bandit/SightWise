from collections import defaultdict


class OutdoorDetector:
    """
    Outdoor object detection and scene description.

    VisionManager is responsible for loading/unloading
    the actual YOLO model. This class only performs
    detection on a supplied frame.
    """

    def __init__(self, confidence=0.25):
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

        Larger object in frame = closer object.
        """

        if frame_height <= 0:
            return "far"

        height_ratio = box_height / frame_height

        if height_ratio > 0.40:
            return "very close"

        elif height_ratio > 0.20:
            return "close"

        elif height_ratio > 0.10:
            return "ahead"

        else:
            return "far"

    # ---------------------------------------------------------
    # DETECTION
    # ---------------------------------------------------------

    def detect_and_describe(self, frame, model):
        """
        Run outdoor detection on one camera frame.

        Args:
            frame: OpenCV BGR image
            model: Loaded outdoor YOLO model from VisionManager

        Returns:
            List of human-readable descriptions.
        """

        if frame is None:
            print("[OUTDOOR] No frame received.")
            return []

        if model is None:
            print("[OUTDOOR] No model supplied.")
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

                # Class ID
                class_id = int(box.cls[0])

                # Class name
                class_name = result.names[class_id]

                # Bounding box
                x1, y1, x2, y2 = box.xyxy[0].tolist()

                # Center of object
                x_center = (x1 + x2) / 2

                # Object height
                box_height = y2 - y1

                # Position
                position = self.get_frame_position(
                    x_center,
                    frame_width
                )

                # Approximate distance
                distance = self.get_distance_category(
                    box_height,
                    frame_height
                )

                # Group identical objects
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

            print("[OUTDOOR ERROR] Detection failed:")
            print(e)

            return []

    # ---------------------------------------------------------
    # SIMPLE SUMMARY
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
