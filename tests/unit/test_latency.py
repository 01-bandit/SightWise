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
    assert tts.cached("x", render_fn=lambda text, path: False) is None
    assert list(tmp_path.iterdir()) == []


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
    now = time.monotonic()
    eng._snapshot, eng._snapshot_time = [], now
    eng._recent = {i: (dict(it, id=i, role="general", box=(0, 0, 1, 1)), now - it.pop("age", 0.0))
                   for i, it in enumerate(items)}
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
    assert d.format_response("10_front", 0.2) == "This is a 10 rupee note."
    assert "confident" not in d.format_response("50_back", 0.1)
