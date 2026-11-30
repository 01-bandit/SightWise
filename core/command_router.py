import re

# "take me to", but also what the mic often hears: "take me too", "take me two"
NAV_START = re.compile(
    r"\b(?:take me|navigate|navigation|directions|guide me|walk me|bring me)"
    r"\s+(?:to|too|two|2)\s+(.+)"
)


class CommandRouter:
    """
    Routes typed user commands to the correct SightWise module.

    Current development version:
        User types command
        System processes command
        Response is printed

    Later:
        Typed command -> Vosk STT
        Printed response -> TTS + speaker
    """

    def __init__(
        self,
        vision_manager,
        camera,
        outdoor_detector,
        indoor_detector,
        currency_detector,
        ocr_reader,
        nav_module
    ):
        self.vision = vision_manager
        self.camera = camera
        self.outdoor_detector = outdoor_detector
        self.indoor_detector = indoor_detector
        self.currency_detector = currency_detector
        self.ocr_reader = ocr_reader
        self.nav_module = nav_module

    def route(self, command):
        """
        Process one user command.

        Returns:
            Response string
        """

        if not command:
            return "I did not hear a command."

        command = command.lower().strip()

        print(f"\n[COMMAND] {command}")

        # ==========================================
        # 1. LOCATION MODE SWITCHING
        # ==========================================

        if self.is_outdoor_command(command):
            return self.handle_outdoor_mode()

        if self.is_indoor_command(command):
            return self.handle_indoor_mode()

        # ==========================================
        # 2. NAVIGATION
        # Checked before currency / OCR / scan so a destination like
        # "take me to the reading room" is not mistaken for "read".
        # ==========================================

        if self.is_navigation_command(command):
            return self.handle_navigation(command)

        # ==========================================
        # 3. CURRENCY
        # ==========================================

        if self.is_currency_command(command):
            return self.handle_currency()

        # ==========================================
        # 4. OCR
        # ==========================================

        if self.is_ocr_command(command):
            return self.handle_ocr()

        # ==========================================
        # 5. OBJECT DETECTION
        # ==========================================

        if self.is_scan_command(command):
            return self.handle_scan()

        # ==========================================
        # 6. UNKNOWN COMMAND
        # ==========================================

        return (
            "I do not understand that command. "
            "Please say outside, inside, scan, "
            "read text, identify currency, or navigate."
        )

    # ==================================================
    # COMMAND MATCHING
    # ==================================================

    def can_handle(self, command):
        """True if this is a mode, currency, OCR, scan, or navigation command."""
        command = command.lower().strip()
        return (
            self.is_outdoor_command(command)
            or self.is_indoor_command(command)
            or self.is_currency_command(command)
            or self.is_ocr_command(command)
            or self.is_scan_command(command)
            or self.is_navigation_command(command)
        )

    @staticmethod
    def _has_phrase(command, phrases):
        """Whole-word match, so 'read' does not match 'ready'."""
        return any(
            re.search(r"\b" + re.escape(phrase) + r"\b", command)
            for phrase in phrases
        )

    def is_outdoor_command(self, command):
        commands = [
            "i am outside",
            "i'm outside",
            "outside",
            "go outside",
            "switch to outdoor",
            "outdoor mode",
            "outdoor",
            "yes i am outside"
        ]

        return command in commands

    def is_indoor_command(self, command):
        commands = [
            "i am inside",
            "i'm inside",
            "inside",
            "go inside",
            "switch to indoor",
            "indoor mode",
            "indoor",
            "yes i am inside"
        ]

        return command in commands

    def is_currency_command(self, command):
        phrases = [
            "currency",
            "currency note",
            "identify currency",
            "identify the currency",
            "identify note",
            "identify the currency note",
            "what currency",
            "what note",
            "tell me what currency note this is",
            "tell me what note this is"
        ]

        return self._has_phrase(command, phrases)

    def is_ocr_command(self, command):
        phrases = [
            "read text",
            "read the text",
            "read this",
            "scan text",
            "read",
            "ocr",
            "what does this say",
            "what is written"
        ]

        return self._has_phrase(command, phrases)

    def is_scan_command(self, command):
        phrases = [
            "scan",
            "scan what is in front of me",
            "what is in front of me",
            "what do you see",
            "describe what you see",
            "detect objects",
            "what is in front",
            "what is ahead",
            "what is around me",
            "what is in here",
            "describe around",
            "describe my surroundings",
            "tell me what you see",
            "scan surroundings",
            "object detection"
        ]

        return self._has_phrase(command, phrases)

    def is_navigation_command(self, command):
        if NAV_START.search(command):
            return True

        phrases = [
            "stop navigation",
            "cancel navigation",
            "cancel route",
            "where am i",
            "navigation status"
        ]

        return self._has_phrase(command, phrases)

    # ==================================================
    # MODE HANDLERS
    # ==================================================

    def handle_outdoor_mode(self):
        print("[ROUTER] Switching to outdoor mode...")

        if not self.vision.set_location_mode("outdoor"):
            return "I could not switch to outdoor mode."

        model = self.vision.load_detection_model()

        if model is None:
            return "I could not load the outdoor detection model."

        return "Outdoor mode activated."

    def handle_indoor_mode(self):
        print("[ROUTER] Switching to indoor mode...")

        if not self.vision.set_location_mode("indoor"):
            return "I could not switch to indoor mode."

        model = self.vision.load_detection_model()

        if model is None:
            return "I could not load the indoor detection model."

        return "Indoor mode activated."

    # ==================================================
    # VISION HANDLERS
    # ==================================================

    def handle_scan(self):
        print("[ROUTER] Processing scan request...")

        location_mode = self.vision.get_location_mode()

        if location_mode is None:
            return (
                "Please tell me whether you are "
                "inside or outside first."
            )

        # Make sure the correct detection model is loaded.
        model = self.vision.load_detection_model()

        if model is None:
            return "I could not load the detection model."

        # Capture ONLY the current frame.
        print("[ROUTER] Capturing current camera frame...")
        frame = self.camera.get_frame()

        if frame is None:
            return "I could not capture an image from the camera."

        print(f"[ROUTER] Location mode: {location_mode}")

        if location_mode == "outdoor":

            descriptions = (
                self.outdoor_detector.detect_and_describe(
                    frame,
                    model
                )
            )

            response = self.outdoor_detector.get_summary(
                descriptions
            )

        else:

            descriptions = (
                self.indoor_detector.detect_and_describe(
                    frame,
                    model
                )
            )

            response = self.indoor_detector.get_summary(
                descriptions
            )

        return response

    def handle_currency(self):
        print("[ROUTER] Processing currency request...")

        model = self.vision.load_currency_model()

        if model is None:
            return "I could not load the currency model."

        # full-resolution still (not the 720p stream): notes need the detail
        print("[ROUTER] Capturing full-resolution still...")
        frame = self.camera.capture_still()

        if frame is None:
            return "I could not capture an image from the camera."

        return self.currency_detector.detect_and_describe(
            frame,
            model
        )

    def handle_ocr(self):
        print("[ROUTER] Processing OCR request...")

        if not self.vision.prepare_ocr():
            return "I could not prepare the OCR system."

        # full-resolution still (not the 720p stream): small print needs every pixel
        print("[ROUTER] Capturing full-resolution still...")
        frame = self.camera.capture_still()

        if frame is None:
            return "I could not capture an image from the camera."

        text = self.ocr_reader.read(frame)

        return self.ocr_reader.get_response(text)

    # ==================================================
    # NAVIGATION HANDLER
    # ==================================================

    def handle_navigation(self, command):
        print("[ROUTER] Processing navigation request...")

        if (
            "stop navigation" in command
            or "cancel navigation" in command
            or "cancel route" in command
        ):
            return self.nav_module.stop_navigation()

        if "where am i" in command or "navigation status" in command:
            return self.nav_module.get_status()

        # Extract destination (e.g., "take me to library")
        match = NAV_START.search(command)
        if match:
            destination = match.group(1).strip(" .,!?")
            destination = re.sub(r"\s+please$", "", destination)
            if destination:
                print(f"[ROUTER] Destination heard: {destination}")
                return self.nav_module.start_navigation(destination)

        return "Please specify a destination, for example: take me to the park."