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
    assert "metre" in eng.describe()
    eng.speak_distances = False
    assert eng.describe() == "Person ahead."

    from modules.perception.hazard import HazardEvent
    eng._announce(HazardEvent(1, "person", "ahead", 0.4, 0.0, 0.9, 1.0))
    assert Sink.said[-1] == "person_ahead_near"                      # not "close"
    eng.speak_distances = True
    eng._announce(HazardEvent(2, "person", "ahead", 0.4, 0.0, 0.9, 2.0))
    assert Sink.said[-1] == "person_ahead_close"
