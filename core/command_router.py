"""Command router: turns one recognised user command into an action and a spoken reply.

Fits in the system like this:
    microphone / keyboard -> main.py command loop -> CommandRouter.route(text) -> reply text -> sink

Changes for v3 (plan step 7.1, decisions D4 and D17):
  * Navigation never blocks anything. Planning a route (GPS fix + shortest path) can take seconds, so
    it runs in a background thread and its result is spoken through say_fn when ready. While a route
    is active, every other command (scan, read, currency, mode switch) still works; only
    "stop navigation" ends the route.
  * "What is in front of me" is answered from the perception thread's world model (the tracker's
    current objects), instantly, instead of grabbing a frame and running a slow fresh detection.
  * Indoor/outdoor switching tells the perception thread to swap its detector model.
  * Class-name clean-up ("Car"/"car", "Speed Breaker") is no longer done here or in the old detector
    helpers: modules/perception/classes.py does it once for everything.
  * The router never stops the safety layer; it does not even hold a reference to it.
"""

import re
import threading
import time

from modules.speech import phrases

# "take me to", but also what the mic often hears: "take me too", "take me two"
NAV_START = re.compile(
    r"\b(?:take me|navigate|navigation|directions|guide me|walk me|bring me)"
    r"\s+(?:to|too|two|2)\s+(.+)"
)

# Command phrases, at module level so core/commands.py can build the speech-recognition grammar
# and the command list from the same source.
OUTDOOR_PHRASES = [
    "i am outside",
    "i'm outside",
    "outside",
    "go outside",
    "switch to outdoor",
    "outdoor mode",
    "outdoor",
    "yes i am outside"
]

INDOOR_PHRASES = [
    "i am inside",
    "i'm inside",
    "inside",
    "go inside",
    "switch to indoor",
    "indoor mode",
    "indoor",
    "yes i am inside"
]

CURRENCY_PHRASES = [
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

OCR_PHRASES = [
    "read text",
    "read the text",
    "read this",
    "scan text",
    "read",
    "ocr",
    "what does this say",
    "what is written"
]

SCAN_PHRASES = [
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

NAV_CONTROL_PHRASES = [
    "stop navigation",
    "cancel navigation",
    "cancel route",
    "where am i",
    "navigation status"
]

# The navigation module still says this when a route starts; it is no longer true (D4), so we cut it.
_OLD_BLOCKING_SENTENCE = "Only the command stop navigation will work until you arrive."


class CommandRouter:
    """Routes user commands to the correct SightWise module and returns the reply text."""

    def __init__(
        self,
        vision_manager,
        camera,
        currency_detector,
        ocr_reader,
        nav_module,
        perception=None,
        say_fn=None,
        outdoor_detector=None,      # old scene helpers: no longer used, kept so old callers still work
        indoor_detector=None,
    ):
        self.vision = vision_manager
        self.camera = camera                    # anything with get_frame() and capture_still()
        self.currency_detector = currency_detector
        self.ocr_reader = ocr_reader
        self.nav_module = nav_module
        self.perception = perception            # PerceptionEngine, or None (scan falls back)
        self.say_fn = say_fn or print           # speaks results that arrive later (navigation)
        self._nav_thread = None                 # background route planning
        self._nav_cancel = threading.Event()    # "stop navigation" said while still planning

    def route(self, command):
        """Process one user command. Returns the reply string."""

        if not command:
            return "I did not hear a command."

        command = command.lower().strip()

        print(f"\n[COMMAND] {command}")

        # 1. Location mode switching
        if self.is_outdoor_command(command):
            return self.handle_mode("outdoor")

        if self.is_indoor_command(command):
            return self.handle_mode("indoor")

        # 2. Navigation. Checked before currency / OCR / scan so a destination like
        #    "take me to the reading room" is not mistaken for "read".
        if self.is_navigation_command(command):
            return self.handle_navigation(command)

        # 3. Currency
        if self.is_currency_command(command):
            return self.handle_currency()

        # 4. OCR
        if self.is_ocr_command(command):
            return self.handle_ocr()

        # 5. Object detection / "what is in front of me"
        if self.is_scan_command(command):
            return self.handle_scan()

        # 6. Unknown command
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
    def _has_phrase(command, phrases_list):
        """Whole-word match, so 'read' does not match 'ready'."""
        return any(
            re.search(r"\b" + re.escape(phrase) + r"\b", command)
            for phrase in phrases_list
        )

    def is_outdoor_command(self, command):
        commands = OUTDOOR_PHRASES

        return command in commands

    def is_indoor_command(self, command):
        commands = INDOOR_PHRASES

        return command in commands

    def is_currency_command(self, command):
        phrases_list = CURRENCY_PHRASES

        return self._has_phrase(command, phrases_list)

    def is_ocr_command(self, command):
        phrases_list = OCR_PHRASES

        return self._has_phrase(command, phrases_list)

    def is_scan_command(self, command):
        phrases_list = SCAN_PHRASES

        return self._has_phrase(command, phrases_list)

    def is_navigation_command(self, command):
        if NAV_START.search(command):
            return True

        phrases_list = NAV_CONTROL_PHRASES

        return self._has_phrase(command, phrases_list)

    # ==================================================
    # MODE HANDLER
    # ==================================================

    def handle_mode(self, mode):
        """Switch indoor/outdoor. With the perception thread running, it swaps its own model
        between two frames; we don't load a second copy here."""
        print(f"[ROUTER] Switching to {mode} mode...")

        if not self.vision.set_location_mode(mode):
            return f"I could not switch to {mode} mode."

        if self.perception is not None:
            self.perception.set_mode(mode)
        elif self.vision.load_detection_model() is None:
            return f"I could not load the {mode} detection model."

        return phrases.text(f"sys_mode_{mode}")

    # Old names, kept so older scripts calling them still work.
    def handle_outdoor_mode(self):
        return self.handle_mode("outdoor")

    def handle_indoor_mode(self):
        return self.handle_mode("indoor")

    # ==================================================
    # VISION HANDLERS
    # ==================================================

    def handle_scan(self):
        print("[ROUTER] Processing scan request...")

        # Normal case: answer from the world model, instantly.
        if self.perception is not None:
            return self.perception.describe()

        # Fallback (no perception thread, e.g. an old test script): one fresh detection.
        location_mode = self.vision.get_location_mode()
        if location_mode is None:
            return "Please tell me whether you are inside or outside first."

        model = self.vision.load_detection_model()
        if model is None:
            return "I could not load the detection model."

        frame = self.camera.get_frame()
        if frame is None:
            return "I could not capture an image from the camera."

        from modules.perception.detector import Detector   # canonical class names (classes.py)
        names = sorted({d.cls for d in Detector(model).detect(frame)})
        if not names:
            return phrases.text("sys_nothing_ahead")
        return "I can see " + ", ".join(phrases.spoken_name(n).lower() for n in names) + "."

    def handle_currency(self):
        print("[ROUTER] Processing currency request...")

        # The perception thread has its own detection model, so loading the currency model here
        # does not interrupt hazard detection.
        lock = getattr(self.vision, "currency_lock", None)
        if lock is not None:
            with lock:                          # waits for the start-up preload, never runs alongside it
                return self._currency_locked()
        return self._currency_locked()

    def _currency_locked(self):
        model = self.vision.load_currency_model()

        if model is None:
            return "I could not load the currency model."

        # full-resolution still (not the 720p stream): notes need the detail
        print("[ROUTER] Capturing full-resolution still...")
        frame = self.camera.capture_still()

        if frame is None:
            return "I could not capture an image from the camera."

        from modules.alerts.speech_gate import GATE
        with GATE.busy():                 # ~1-2 s classification, done standing still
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

        # Reading is done standing still: detection slows to PAUSED_DETECTION_INTERVAL_S meanwhile so
        # Tesseract gets the cores (2026-12-10: OCR took 8 s live with YOLO running flat out).
        from modules.alerts.speech_gate import GATE
        with GATE.busy():
            text = self.ocr_reader.read(frame)

        return self.ocr_reader.get_response(text)

    # ==================================================
    # NAVIGATION HANDLER
    # ==================================================

    @property
    def is_navigating(self):
        planning = self._nav_thread is not None and self._nav_thread.is_alive()
        return planning or bool(self.nav_module and self.nav_module.is_navigating)

    def handle_navigation(self, command):
        print("[ROUTER] Processing navigation request...")

        if self.nav_module is None:
            return "Navigation is not available."

        if (
            "stop navigation" in command
            or "cancel navigation" in command
            or "cancel route" in command
        ):
            return self.stop_navigation()

        if "where am i" in command or "navigation status" in command:
            return self.nav_module.get_status()

        # Extract destination (e.g., "take me to library")
        match = NAV_START.search(command)
        if match:
            destination = match.group(1).strip(" .,!?")
            destination = re.sub(r"\s+please$", "", destination)
            if destination:
                print(f"[ROUTER] Destination heard: {destination}")
                return self.start_navigation(destination)

        return "Please specify a destination, for example: take me to the park."

    def start_navigation(self, destination):
        """Plan the route in a background thread and return at once (D4)."""
        if self.is_navigating:
            return "Navigation is already running. Say stop navigation first."
        self._nav_cancel.clear()
        self._nav_thread = threading.Thread(
            target=self._plan_route, args=(destination,), name="NavPlanner", daemon=True)
        self._nav_thread.start()
        return f"Finding a route to {destination}."

    def _plan_route(self, destination):
        t0 = time.monotonic()
        try:
            reply = self.nav_module.start_navigation(destination)   # GPS + route: may take seconds
        except Exception as e:
            reply = f"Navigation failed: {e}"
        # If planning failed very fast (e.g. no GPS fix), wait a moment so the immediate
        # "Finding a route..." reply is queued first and the user hears them in order.
        time.sleep(max(0.0, 0.5 - (time.monotonic() - t0)))
        if self._nav_cancel.is_set():
            # "stop navigation" came while we were still planning: undo the start silently.
            if self.nav_module.is_navigating:
                self.nav_module.stop_navigation()
            return
        self.say_fn(reply.replace(_OLD_BLOCKING_SENTENCE, "").strip())

    def stop_navigation(self):
        self._nav_cancel.set()                  # also cancels a route that is still being planned
        planning = self._nav_thread is not None and self._nav_thread.is_alive()
        if self.nav_module.is_navigating:
            self.nav_module.stop_navigation()
            return phrases.text("sys_nav_stopped")
        if planning:
            return phrases.text("sys_nav_stopped")
        return "No active navigation session to stop."
