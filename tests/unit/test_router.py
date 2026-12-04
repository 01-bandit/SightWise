"""Router + command loop (plan step 7.1, D4, D17).

  * "goodbye" ends the conversation but never stops the perception thread or the safety monitor;
  * navigation (even a slow route plan) never blocks a scan command, and "stop navigation" cancels it;
  * "switch to outdoor" makes the perception thread swap its detector model.
Everything runs with fakes: no camera, model, GPS or audio needed.
"""
import threading
import time

import numpy as np

from core.assistant import Assistant
from core.command_router import CommandRouter
from core.conversation import GOODBYE_REPLY
from modules.perception.engine import PerceptionEngine


# ---- fakes ------------------------------------------------------------------------------------

class _T:
    """Looks like a torch tensor for Detector: .cpu().numpy()."""
    def __init__(self, a):
        self.a = np.asarray(a)

    def cpu(self):
        return self

    def numpy(self):
        return self.a


class FakeModel:
    """A YOLO stand-in that always 'sees' one chair in the middle of the picture."""
    def __init__(self, name):
        self.name = name

    class _Boxes:
        xyxy = _T([[600.0, 300.0, 700.0, 600.0]])
        cls = _T([0])
        conf = _T([0.9])

        def __len__(self):
            return 1

    class _Result:
        names = {0: "chair"}

    def __call__(self, frame, conf=0.3, verbose=False):
        result = self._Result()
        result.boxes = self._Boxes()
        return [result]


class FakeSource:
    """Delivers a new black 1280x720 frame on every call, 0.2 s apart in 'camera time'."""
    def __init__(self):
        self.seq = 0
        self.frame = np.zeros((720, 1280, 3), np.uint8)

    def latest(self):
        self.seq += 1
        return self.frame, self.seq * 0.2, self.seq

    def get_frame(self):
        return self.frame

    def capture_still(self):
        return self.frame


class FakeSink:
    def __init__(self):
        self.said = []

    def say(self, pid, priority=2, ttl_ms=1500):
        self.said.append((pid, priority))

    def say_text(self, text, priority=2, wait=False, ttl_ms=None):
        self.said.append((text, priority))


class FakeVision:
    def __init__(self):
        self.mode = None

    def set_location_mode(self, mode):
        self.mode = mode
        return True

    def get_location_mode(self):
        return self.mode

    def load_detection_model(self):
        return FakeModel(self.mode)


class SlowNav:
    """Navigation whose route planning takes 1 s, like a real GPS fix + route search."""
    def __init__(self):
        self.is_navigating = False
        self.stopped = 0

    def start_navigation(self, dest):
        time.sleep(1.0)
        self.is_navigating = True
        return f"Starting navigation to {dest}. Only the command stop navigation will work until you arrive."

    def stop_navigation(self):
        self.is_navigating = False
        self.stopped += 1
        return "Navigation stopped."

    def get_status(self):
        return "Somewhere."


def make_engine(loads=None):
    loads = loads if loads is not None else []

    def loader(mode):
        loads.append(mode)
        return FakeModel(mode)
    return PerceptionEngine(FakeSource(), FakeSink(), mode="indoor", model_loader=loader,
                            score_fn=lambda *a: 0.9), loads


def make_router(engine=None, nav=None, said=None):
    said = said if said is not None else []
    return CommandRouter(FakeVision(), FakeSource(), currency_detector=None, ocr_reader=None,
                         nav_module=nav or SlowNav(), perception=engine, say_fn=said.append)


# ---- tests --------------------------------------------------------------------------------------

class PacedSource(FakeSource):
    """Like a real camera: a new frame only every 20 ms (the threaded test would otherwise spin)."""
    def latest(self):
        time.sleep(0.02)
        return super().latest()


def test_goodbye_does_not_stop_perception_or_safety():
    engine, _ = make_engine()
    engine.source = PacedSource()
    engine.start()
    safety_stop = threading.Event()               # stands in for the SafetyMonitor thread
    safety = threading.Thread(target=safety_stop.wait, daemon=True)
    safety.start()
    assistant = Assistant(make_router(engine))

    time.sleep(0.3)
    frames_before = engine.frames_done
    assert assistant.handle("voice", "goodbye") == GOODBYE_REPLY
    assert assistant.handle("voice", "bye bye sight wise") == GOODBYE_REPLY
    time.sleep(0.3)

    assert engine.is_running() and engine.frames_done > frames_before   # still detecting
    assert safety.is_alive()                                             # still guarding
    assert assistant.conversation_active is False
    # and the assistant still answers afterwards
    assert assistant.handle("typed", "what is in front of me") is not None
    assert assistant.conversation_active is True
    engine.stop()
    safety_stop.set()


def test_navigation_does_not_block_scan_and_stop_cancels():
    engine, _ = make_engine()
    for _ in range(3):
        engine.step()                             # build a world model with the chair confirmed
    nav, said = SlowNav(), []
    router = make_router(engine, nav, said)
    assistant = Assistant(router)

    t0 = time.monotonic()
    reply = assistant.handle("voice", "take me to the library")
    assert time.monotonic() - t0 < 0.2            # returned at once, planning runs in the background
    assert "library" in reply and router.is_navigating

    t0 = time.monotonic()
    scan = assistant.handle("voice", "what is in front of me")
    assert time.monotonic() - t0 < 0.2            # not blocked by navigation
    assert "Chair ahead" in scan

    time.sleep(1.2)                               # route planned, guidance active
    assert nav.is_navigating
    assert said and "Only the command" not in said[-1]   # the old blocking promise is removed
    # other commands still work during an active route
    assert "Chair" in assistant.handle("voice", "scan")
    assert assistant.handle("voice", "stop navigation") == "Navigation stopped."
    assert not nav.is_navigating and not router.is_navigating


def test_stop_navigation_while_still_planning():
    nav = SlowNav()
    router = make_router(make_engine()[0], nav)
    router.route("take me to the park")
    router.route("stop navigation")               # said before the plan finished
    time.sleep(1.2)
    assert not nav.is_navigating                  # the late plan was undone


def test_mode_switch_swaps_detector_model():
    engine, loads = make_engine()
    engine.step()
    assert loads == ["indoor"] and engine.detector.model.name == "indoor"
    router = make_router(engine)

    assert router.route("switch to outdoor") == "Outdoor mode."
    engine.step()                                  # the swap happens between frames
    assert loads == ["indoor", "outdoor"] and engine.detector.model.name == "outdoor"
    assert engine.mode == "outdoor"

    assert router.route("indoor mode") == "Indoor mode."
    engine.step()
    assert loads[-1] == "indoor" and engine.detector.model.name == "indoor"
