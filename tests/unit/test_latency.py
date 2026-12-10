"""Latency work (2026-12-10): busy flag pauses detection, TTS sentence cache, no distances with safety off."""
import config
from modules.alerts import tts
from modules.alerts.speech_gate import SpeechGate


def test_busy_flag_nests():
    g = SpeechGate()
    assert not g.is_busy()
    with g.busy():
        with g.busy():
            assert g.is_busy()
        assert g.is_busy()
    assert not g.is_busy()


def test_tts_cache_renders_once_then_hits(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TTS_CACHE_DIR", tmp_path)
    calls = []

    def fake_render(text, path):
        calls.append(text)
        path.write_bytes(b"RIFF" + b"\\0" * 100)
        return True

    p1 = tts.cached("Safety sensors on.", render_fn=fake_render)
    p2 = tts.cached("Safety sensors on.", render_fn=fake_render)
    assert p1 == p2 and p1.exists() and calls == ["Safety sensors on."]
    assert tts.cached("Something else.", render_fn=fake_render) != p1
    assert not list(tmp_path.glob("*.tmp"))


def test_tts_cache_failed_render_leaves_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TTS_CACHE_DIR", tmp_path)
    monkeypatch.setattr(tts, "render_espeak", lambda text, path: False)
    assert tts.cached("x", render_fn=lambda text, path: False) is None
    assert list(tmp_path.iterdir()) == []


def test_espeak_fallback_is_spoken_but_never_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TTS_CACHE_DIR", tmp_path)
    monkeypatch.setattr(tts, "render_espeak", lambda text, path: path.write_bytes(b"x" * 100) or True)
    p = tts.cached("hello there", render_fn=lambda text, path: False)
    assert p is not None and p != tts.cache_path("hello there") and not tts.cache_path("hello there").exists()


def test_tts_cache_is_pruned(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TTS_CACHE_DIR", tmp_path)
    monkeypatch.setattr(config, "TTS_CACHE_MAX_FILES", 3)
    for k in range(6):
        tts.cached(f"sentence {k}.", render_fn=lambda text, path: path.write_bytes(b"x" * 100) or True)
    assert len(list(tmp_path.glob("*.wav"))) == 3


def test_describe_and_alerts_drop_distances_when_safety_is_off():
    from modules.perception.engine import PerceptionEngine

    class Sink:
        said = []

        def say(self, pid, priority=2, ttl_ms=0):
            Sink.said.append(pid)

    eng = PerceptionEngine(source=None, sink=Sink(), model_loader=lambda m: None)
    eng._snapshot = [{"id": 1, "cls": "person", "role": "hazard", "side": "ahead", "distance_m": 1.2,
                      "box": (0, 0, 1, 1)}]
    import time
    eng._snapshot_time = time.monotonic()
    eng._recent = {1: (eng._snapshot[0], time.monotonic())}
    assert "metre" in eng.describe()
    eng.speak_distances = False
    assert eng.describe() == "Person ahead."

    from modules.perception.hazard import HazardEvent
    eng._announce(HazardEvent(1, "person", "ahead", 0.4, 0.0, 0.9, 1.0))
    assert Sink.said[-1] == "person_ahead_near"                      # not "close"
    eng.speak_distances = True
    eng._announce(HazardEvent(2, "person", "ahead", 0.4, 0.0, 0.9, 2.0))
    assert Sink.said[-1] == "person_ahead_close"


def _engine_with(items):
    import time
    from modules.perception.engine import PerceptionEngine
    eng = PerceptionEngine(source=None, sink=None, model_loader=lambda m: None)
    from modules.perception.hazard import Geometry
    eng.scorer = type("S", (), {"geo": Geometry(720, 1280)})()
    now = time.monotonic()
    eng._snapshot, eng._snapshot_time = [], now
    eng._recent = {i: (dict(it, id=i, role="general", box=it.pop("box", (300, 500, 420, 700))),
                       now - it.pop("age", 0.0)) for i, it in enumerate(items)}
    return eng


def test_describe_remembers_the_last_seconds_and_merges_duplicates():
    eng = _engine_with([{"cls": "laptop", "side": "ahead", "distance_m": 2.0},
                        {"cls": "laptop", "side": "ahead", "distance_m": 3.5},          # same laptop twice
                        {"cls": "bottle", "side": "left", "distance_m": None, "age": 3.0},   # seen 3 s ago
                        {"cls": "chair", "side": "right", "distance_m": 1.0, "age": 9.0}])   # too old
    assert eng.describe() == "Laptop ahead, about 2 metres. Bottle on your left."


def test_find_one_class():
    eng = _engine_with([{"cls": "bottle", "side": "left", "distance_m": None}])
    assert eng.find("bottle") == "Yes. Bottle on your left."
    assert eng.find("door") == "No door in view."


def test_object_questions_are_parsed():
    from core.objects import parse_query
    assert parse_query("is there any water bottle here in frame") == "bottle"
    assert parse_query("any door") == "door"
    assert parse_query("any person nearby") == "person"
    assert parse_query("is there a remote microphone in front of me") == "remote_control"
    assert parse_query("where is my phone") == "smartphone"
    assert parse_query("what is in front of me") is None
    assert parse_query("i have got a bottle") is None


def test_currency_wording_has_no_not_confident():
    from modules.currency.detector import CurrencyDetector
    d = CurrencyDetector()
    assert d.format_response("10_front", 0.9) == "You are holding a 10 rupee note, front side."
    assert d.format_response("10_front", 0.45) == "This is a 10 rupee note."
    assert d.format_response("10_front", 0.31) == "This is a 10 rupee note."
    assert d.format_response("20_front", 0.08) == "I can't see a note clearly, hold it closer."   # black frame
    assert "confident" not in d.format_response("50_back", 0.1)


def test_answer_is_ranked_by_what_is_most_in_front():
    eng = _engine_with([{"cls": "door", "side": "left", "distance_m": 1.0, "box": (0, 300, 150, 1000)},
                        {"cls": "laptop", "side": "ahead", "distance_m": None, "box": (250, 600, 470, 800)},
                        {"cls": "bottle", "side": "ahead", "distance_m": None, "box": (330, 650, 390, 760)}])
    assert eng.describe() == "Laptop ahead. Bottle ahead. Door on your left, about 1 metre."


def test_fresh_detection_is_merged_without_waiting_for_tracks():
    import numpy as np
    from modules.perception.detector import Detection
    eng = _engine_with([])

    class Src:
        def latest(self):
            return np.zeros((1280, 720, 3), np.uint8), 0.0, 1

    class Det:
        def detect(self, frame):
            return [Detection("smartphone", 0.6, (300, 500, 420, 760), "smartphone"),
                    Detection("person", 0.35, (100, 900, 600, 1280), "person")]   # own lap: filtered
    eng.source, eng.detector = Src(), Det()
    assert eng.describe() == "Phone ahead."           # no distance for a handheld object either


def test_self_filter_and_silenced_raw_label():
    from modules.perception.detector import Detection, keep
    dets = [Detection("person", 0.35, (100, 900, 600, 1280), "person"),       # own lap: dropped
            Detection("person", 0.70, (100, 900, 600, 1280), "person"),       # confident: kept
            Detection("person", 0.35, (100, 200, 600, 1280), "person"),       # head in upper half: kept
            Detection("speed_breaker", 0.9, (0, 0, 10, 10), "speed_breaker"),   # AP 0.08 label: dropped
            Detection("speed_breaker", 0.9, (0, 0, 10, 10), "Speed Breaker")]   # AP 0.40 label: kept
    assert [(d.conf, d.raw) for d in keep(dets, 1280)] == [(0.70, "person"), (0.35, "person"),
                                                          (0.9, "Speed Breaker")]


def test_weak_classes_are_ask_only_and_handheld_have_no_distance():
    from modules.perception import classes
    from modules.perception.hazard import Geometry
    for c in ("medicine_box", "medicine_strip", "travel_bag"):
        assert classes.CLASSES[c].role == classes.IGNORE
    geo = Geometry(720, 1280)
    assert geo.distance((300, 500, 420, 900), classes.info("smartphone")) is None
    assert geo.distance((300, 500, 420, 900), classes.info("chair")) is not None


def test_sight_wise_prefix():
    from core.assistant import Assistant, WAKE_REPLY
    from modules.alerts.speech_gate import SpeechGate

    class LLM:
        asked = []

        def reply(self, q):
            LLM.asked.append(q)
            return "He was a poet."

    class Router:
        perception = None

        def can_handle(self, c):
            return c == "what is in front of me"

        def route(self, c):
            return "scan"
    a = Assistant(Router(), gate=SpeechGate(clock=lambda: 0.0), llm=LLM())
    assert a.handle("voice", "sight wise what is in front of me") == "scan"      # command first
    assert a.handle("voice", "sight wise wake up") == WAKE_REPLY                 # never the LLM
    assert a.handle("voice", "sight wise who is allama iqbal") == "He was a poet."
    assert a.handle("voice", "sight wise allama iqbal poetry") == "He was a poet."   # no question word
    assert LLM.asked == ["who is allama iqbal", "allama iqbal poetry"]


def test_review_fixes_fuzzy_protection_and_standby_wake():
    from core import commands
    for chatter in ["city off", "safely off", "save to off", "stand back"]:
        assert commands.match(chatter) not in commands.PROTECTED
    assert commands.match("ready") != "read"
    assert commands.match("safety off") == "safety off" and commands.match("50 off") == "safety off"
    from core.assistant import Assistant, WAKE_REPLY
    from modules.alerts.speech_gate import SpeechGate

    class R:
        perception = None

        def can_handle(self, c):
            return False
    a = Assistant(R(), gate=SpeechGate(clock=lambda: 0.0))
    a.standby = True
    assert a.handle("voice", "sight wise is built by three students") is None   # stays asleep
    assert a.handle("voice", "sight wise review") == WAKE_REPLY                 # misheard wake


def test_obstacle_warned_again_once_when_it_becomes_close():
    from modules.perception.hazard import Geometry, HazardScorer
    from modules.perception.tracker import Tracker
    geo = Geometry(1280, 720)
    dist = iter([3.0] * 10 + [1.5] * 400)
    s = HazardScorer(geo, score_fn=lambda *a: 0.9, front_m_fn=lambda: next(dist))
    tr, ev = Tracker(), []
    from modules.perception.detector import Detection
    for k in range(60):                                   # 12 s, box cut by the bottom: ultrasonic distance
        ev += s.update(tr.update([Detection("chair", 0.9, (600, 300, 700, 720))], k * 0.2), k * 0.2)
    assert len(ev) == 2 and ev[0].distance_m == 3.0 and ev[1].distance_m == 1.5   # far, then close: once


def test_empty_scan_uses_the_front_ultrasonic():
    import time as _t
    from modules.perception.engine import PerceptionEngine

    class Src:
        def latest(self):
            return None
    eng = PerceptionEngine(Src(), sink=None)
    assert eng._nothing_seen() == "Nothing detected in front."            # no range sensor at all
    eng.set_range({"type": "range", "sensor": "sonar", "mm": 1100})
    assert eng._nothing_seen() == "I don't see any objects in front. Something is about 1 metre ahead, maybe a wall."
    eng.set_range({"type": "range", "sensor": "sonar", "mm": None})       # no echo
    assert eng._nothing_seen() == "I don't see any objects in front. The way ahead is clear for about 3 metres."
    eng.speak_distances = False                                          # safety off: no metres
    eng.set_range({"type": "range", "sensor": "sonar", "mm": 900})
    assert eng._nothing_seen() == "I don't see any objects in front. Something is ahead, maybe a wall."
