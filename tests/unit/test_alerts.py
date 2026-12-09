"""Alert sink (Phase 5): priority order, P1 interrupts P2, stale drop, factory fallback.

The real aplay is replaced by a fake player whose "playback" lasts a set time, so the tests are
fast, silent and run anywhere.
"""
import sys
import threading
import time
import types

from modules.alerts import sink as sink_mod
from modules.alerts.sink import LocalSink, ReflexSink, make_sink


class FakeProc:
    """Pretends to be an aplay process that plays for `duration` seconds."""
    played = []                       # (path, finished_normally)

    def __init__(self, cmd, duration):
        self.path = cmd[-1]
        self.end = time.monotonic() + duration
        self.killed = False

    def poll(self):
        if self.killed:
            return -15
        if time.monotonic() >= self.end:
            FakeProc.played.append((self.path, True))
            return 0
        return None

    def terminate(self):
        self.killed = True
        FakeProc.played.append((self.path, False))


def make_local(tmp_path, duration=0.3):
    FakeProc.played = []
    for pid in ("chair_ahead_close", "sys_ready", "person_left_near"):
        (tmp_path / f"{pid}.wav").write_bytes(b"x")
    fake_render = lambda text, path: (open(path, "wb").close() or True)   # noqa: E731
    return LocalSink(clips_dir=tmp_path, play_cmd=["aplay"],
                     popen=lambda cmd, **kw: FakeProc(cmd, duration), render_fn=fake_render)


def wait_idle(s, timeout=3.0):
    t0 = time.monotonic()
    while not s.idle() and time.monotonic() - t0 < timeout:
        time.sleep(0.01)
    time.sleep(0.05)


def events(s):
    return [(e, label.split(":")[0]) for _, e, label in s.log]


def test_p1_interrupts_p2(tmp_path):
    s = make_local(tmp_path, duration=0.5)
    s.say("sys_ready", priority=2, ttl_ms=None)
    time.sleep(0.1)                                   # the P2 clip is playing now
    s.say("chair_ahead_close", priority=1)
    wait_idle(s)
    assert ("interrupted", "sys_ready") in events(s)
    assert FakeProc.played[-1] == (str(tmp_path / "chair_ahead_close.wav"), True)
    s.close()


def test_p1_jumps_the_queue(tmp_path):
    s = make_local(tmp_path, duration=0.2)
    s.say("person_left_near", priority=1)            # playing
    time.sleep(0.05)
    s.say("sys_ready", priority=2, ttl_ms=None)      # waiting
    s.say("chair_ahead_close", priority=1)           # waiting, but more important
    wait_idle(s)
    order = [p.split("/")[-1] for p, ok in FakeProc.played if ok]
    assert order == ["person_left_near.wav", "chair_ahead_close.wav", "sys_ready.wav"]
    s.close()


def test_stale_alert_dropped(tmp_path):
    s = make_local(tmp_path, duration=0.4)
    s.say("sys_ready", priority=1, ttl_ms=None)      # blocks the player for 0.4 s
    time.sleep(0.05)
    s.say("chair_ahead_close", priority=1, ttl_ms=100)   # will be 0.35 s late -> dropped
    wait_idle(s)
    assert ("dropped-stale", "chair_ahead_close") in events(s)
    s.close()


def test_say_text_wait_blocks_until_played(tmp_path):
    s = make_local(tmp_path, duration=0.2)
    t0 = time.monotonic()
    s.say_text("hello there", wait=True)
    assert time.monotonic() - t0 >= 0.19
    s.close()


def test_factory_falls_back_to_local_without_reflex(monkeypatch):
    monkeypatch.setitem(sys.modules, "ipc.reflex_client", None)   # import fails
    s, client = make_sink(use_reflex=True, silent=True)
    assert isinstance(s, LocalSink) and client is None
    s.close()


def test_factory_uses_reflex_when_ping_answers(monkeypatch):
    class FakeClient:
        def ping(self, timeout_s):
            return 0.002
    monkeypatch.setitem(sys.modules, "ipc", types.ModuleType("ipc"))
    monkeypatch.setitem(sys.modules, "ipc.reflex_client", types.SimpleNamespace(ReflexClient=FakeClient))
    s, client = make_sink(use_reflex=True)
    assert isinstance(s, ReflexSink) and isinstance(client, FakeClient)
    s.close()


def test_factory_keeps_pinging_while_reflex_starts(monkeypatch):
    """Boot race: the first pings go unanswered, a later one within wait_s is answered."""
    class SlowClient:
        calls = 0

        def ping(self, timeout_s):
            SlowClient.calls += 1
            return 0.002 if SlowClient.calls >= 3 else None
    monkeypatch.setitem(sys.modules, "ipc", types.ModuleType("ipc"))
    monkeypatch.setitem(sys.modules, "ipc.reflex_client", types.SimpleNamespace(ReflexClient=SlowClient))
    s, client = make_sink(use_reflex=True, ping_timeout_s=0.0, wait_s=5.0)
    assert isinstance(s, ReflexSink) and SlowClient.calls == 3
    s.close()


def test_factory_gives_up_after_wait_s(monkeypatch):
    class DeadClient:
        def ping(self, timeout_s):
            return None
    monkeypatch.setitem(sys.modules, "ipc", types.ModuleType("ipc"))
    monkeypatch.setitem(sys.modules, "ipc.reflex_client", types.SimpleNamespace(ReflexClient=DeadClient))
    s, client = make_sink(use_reflex=True, silent=True, ping_timeout_s=0.0, wait_s=0.05)
    assert isinstance(s, LocalSink) and client is None
    s.close()


def test_reflex_sink_sends_clip_id_and_wav(tmp_path, monkeypatch):
    sent = []

    class FakeClient:
        def send_alert(self, priority, clip=None, wav=None, ttl_ms=1500):
            sent.append((priority, clip, wav, ttl_ms))
            return True
    (tmp_path / "chair_ahead_close.wav").write_bytes(b"x")
    import config
    monkeypatch.setattr(config, "TTS_CACHE_DIR", tmp_path / "cache")      # never the real cache
    monkeypatch.setattr(sink_mod, "render_cacheable", lambda text, path: (path.write_bytes(b"x" * 100) or True))
    s = ReflexSink(FakeClient(), clips_dir=tmp_path)
    s.say("chair_ahead_close", priority=1, ttl_ms=1500)
    s.say_text("Free text here", priority=2)
    assert sent[0] == (1, "chair_ahead_close", None, 1500)
    assert sent[1][0] == 2 and sent[1][1] is None and sent[1][2].endswith(".wav")
    s.close()


def test_text_streams_sentence_by_sentence(tmp_path):
    # Each sentence takes 0.2 s to "synthesise" and 0.3 s to "play". Streaming means sentence 1 plays
    # while sentence 2 is synthesised: first sound after ~0.2 s, everything done in ~0.8 s
    # (sequential would be 0.2 + 0.3 + 0.2 + 0.3 = 1.0 s).
    rendered = []

    def slow_render(text, path):
        time.sleep(0.2)
        rendered.append(text)
        open(path, "wb").close()
        return True
    s = LocalSink(clips_dir=tmp_path, play_cmd=["aplay"],
                  popen=lambda cmd, **kw: FakeProc(cmd, 0.3), render_fn=slow_render)
    FakeProc.played = []
    t0 = time.monotonic()
    s.say_text("Chair ahead. Person on your left.", wait=True)
    total = time.monotonic() - t0
    first_play = [t for t, e, _ in s.log if e == "playing"][0] - t0
    assert rendered == ["Chair ahead.", "Person on your left."]
    assert len([ok for _, ok in FakeProc.played if ok]) == 2
    assert first_play < 0.3                       # started before sentence 2 was ready
    assert total < 0.95
    s.close()
