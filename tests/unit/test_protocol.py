"""Tests for ipc/protocol.py and ipc/reflex_client.py (the sw-reflex protocol).

1. Builders/validators: every message round-trips through encode/decode and
   bad messages are rejected with ProtocolError.
2. Loopback: a fake "reflex" made of real pyzmq PULL + PUB sockets bound to
   temporary ipc:// paths talks to a real ReflexClient (commands arrive, events
   reach the callbacks, ping gets a pong, a dead reflex returns False).
3. Optional: if reflex/build/sw-reflex (or $SW_REFLEX_BIN) was built with
   ZeroMQ, run it with --fake and ping it / send an alert.
"""

import os
import subprocess
import tempfile
import threading
import time

import pytest
import zmq

from ipc import protocol
from ipc.reflex_client import ReflexClient

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ------------------------------------------------------------------ builders

def test_alert_roundtrip_clip_and_wav():
    a = protocol.alert(1, clip="car_left", ttl_ms=1200, t=1764850000.25)
    back = protocol.decode(protocol.encode(a))
    assert back == {"type": "alert", "priority": 1, "clip": "car_left", "ttl_ms": 1200, "t": 1764850000.25}
    protocol.validate_command(back)
    w = protocol.alert(2, wav="/tmp/tts.wav")
    assert w["wav"] == "/tmp/tts.wav" and "clip" not in w
    assert abs(w["t"] - time.time()) < 1.0
    assert w["ttl_ms"] == protocol.DEFAULT_TTL_MS


@pytest.mark.parametrize("kwargs", [
    dict(priority=0, clip="x"),            # P0 is internal to reflex
    dict(priority=3, clip="x"),
    dict(priority=True, clip="x"),         # bool is not an int here
    dict(priority=1),                      # neither clip nor wav
    dict(priority=1, clip="x", wav="/a.wav"),
    dict(priority=1, clip="../etc/passwd"),
    dict(priority=1, clip="/abs"),
    dict(priority=1, wav="relative.wav"),
    dict(priority=1, clip="x", ttl_ms=0),
])
def test_alert_rejects_bad(kwargs):
    with pytest.raises(protocol.ProtocolError):
        protocol.alert(**kwargs)


def test_other_commands():
    assert protocol.decode(protocol.encode(protocol.mute(True))) == {"type": "mute", "on": True}
    assert protocol.recalibrate() == {"type": "recalibrate"}
    assert protocol.ping(7) == {"type": "ping", "id": 7}
    for bad in ({"type": "mute", "on": 1}, {"type": "ping"}, {"type": "dance"}, [1]):
        with pytest.raises(protocol.ProtocolError):
            protocol.validate_command(bad)


def test_events_roundtrip_and_validation():
    evs = [
        protocol.range_event("tof_left", 432, t=1.5),
        protocol.range_event("sonar", None, t=1.5),
        protocol.floor_event("drop", 2400, 262, t=2.0),
        protocol.floor_event("unknown", None, None, t=2.0),
        protocol.beep_event("tof_right", 410, t=3.0),
        protocol.pong_event(9, t=4.0),
    ]
    for ev in evs:
        assert protocol.validate_event(protocol.decode(protocol.encode(ev))) == ev
    # exactly what the C++ side emits (copied from reflex/src/core/protocol.cpp output)
    cpp = b'{"type":"floor","state":"obstacle","baseline_mm":2401,"delta_mm":-247,"t":1764856006.976123}'
    assert protocol.validate_event(protocol.decode(cpp))["delta_mm"] == -247
    for bad in ({"type": "range", "sensor": "lidar", "mm": 1, "t": 0},
                {"type": "range", "sensor": "sonar", "t": 0},
                {"type": "floor", "state": "wet", "baseline_mm": None, "delta_mm": None, "t": 0},
                {"type": "pong", "id": "x", "t": 0},
                {"type": "range", "sensor": "sonar", "mm": 1}):
        with pytest.raises(protocol.ProtocolError):
            protocol.validate_event(bad)
    with pytest.raises(protocol.ProtocolError):
        protocol.decode(b"{not json")


# ------------------------------------------------------------------ loopback

@pytest.fixture
def endpoints():
    d = tempfile.mkdtemp(prefix="swipc")
    yield "ipc://%s/cmd" % d, "ipc://%s/evt" % d
    for name in ("cmd", "evt"):
        try:
            os.unlink(os.path.join(d, name))
        except OSError:
            pass
    os.rmdir(d)


class FakeReflex:
    """Stands in for sw-reflex: binds PULL (commands) and PUB (events), answers pings."""

    def __init__(self, cmd, evt):
        self.ctx = zmq.Context()
        self.pull = self.ctx.socket(zmq.PULL)
        self.pull.bind(cmd)
        self.pub = self.ctx.socket(zmq.PUB)
        self.pub.bind(evt)
        self.received = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def loop(self):
        while not self.stop.is_set():
            if self.pull.poll(50):
                msg = protocol.validate_command(protocol.decode(self.pull.recv()))
                self.received.append(msg)
                if msg["type"] == "ping":
                    self.pub.send(protocol.encode(protocol.pong_event(msg["id"])))

    def publish(self, ev):
        self.pub.send(protocol.encode(ev))

    def close(self):
        self.stop.set()
        self.thread.join(1)
        self.pull.close(0)
        self.pub.close(0)
        self.ctx.term()


def _wait(cond, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


def _ping_until_ok(client, tries=20):
    # PUB/SUB "slow joiner": the subscription needs a moment to reach the
    # publisher, and the PUSH connection needs a moment to finish its handshake
    # (until then ping() returns None at once). Retry for up to ~tries * 0.3 s.
    for _ in range(tries):
        rtt = client.ping(0.2)
        if rtt is not None:
            return rtt
        time.sleep(0.1)
    return None


def test_loopback_commands_events_ping(endpoints):
    cmd, evt = endpoints
    fake = FakeReflex(cmd, evt)
    floors, ranges, beeps = [], [], []
    client = ReflexClient(cmd, evt, on_range=ranges.append, on_floor=floors.append, on_beep=beeps.append,
                          context=zmq.Context())
    try:
        rtt = _ping_until_ok(client)
        assert rtt is not None and rtt < 0.2

        assert client.send_alert(1, clip="car_left") is True
        assert client.send_alert(2, wav="/tmp/x.wav", ttl_ms=3000) is True
        assert client.mute(True) and client.recalibrate()
        assert client.send_alert(5, clip="x") is False          # invalid: not sent, no raise
        assert _wait(lambda: len([m for m in fake.received if m["type"] != "ping"]) == 4)
        kinds = [m["type"] for m in fake.received if m["type"] != "ping"]
        assert kinds == ["alert", "alert", "mute", "recalibrate"]   # PUSH/PULL keeps order
        first = [m for m in fake.received if m["type"] == "alert"][0]
        assert first["priority"] == 1 and first["clip"] == "car_left"

        fake.publish(protocol.range_event("tof_left", 432))
        fake.publish(protocol.floor_event("drop", 2400, 262))
        fake.publish(protocol.beep_event("sonar", 2662))
        fake.pub.send(b"garbage")                                # must be ignored, not crash
        assert _wait(lambda: floors and ranges and beeps)
        assert client.latest_range("tof_left")["mm"] == 432
        assert client.latest_range("sonar") is None
        assert client.latest_floor()["state"] == "drop"
        assert client.latest_beep()["sensor"] == "sonar"
        assert _wait(lambda: client.bad_events == 1)
    finally:
        client.close()
        fake.close()


def test_reflex_down_returns_false_and_never_raises(endpoints, caplog):
    cmd, evt = endpoints
    client = ReflexClient(cmd, evt, context=zmq.Context())
    try:
        with caplog.at_level("WARNING"):
            assert client.send_alert(1, clip="car_left") is False
            assert client.send_alert(1, clip="car_left") is False
            assert client.mute(False) is False
        assert client.ping(0.1) is None
        # logged once per outage, not once per call
        assert sum("not reachable" in r.message for r in caplog.records) == 1
    finally:
        client.close()


# ------------------------------------------------------------------ real binary (optional)

def _reflex_bin():
    return os.environ.get("SW_REFLEX_BIN", os.path.join(REPO, "reflex", "build", "sw-reflex"))


def test_against_real_sw_reflex(endpoints):
    binary = _reflex_bin()
    if not os.access(binary, os.X_OK):
        pytest.skip("sw-reflex not built")
    cmd, evt = endpoints
    proc = subprocess.Popen(
        [binary, "--fake", "--audio-device", "null", "--duration", "8",
         "--set", "ipc.cmd_endpoint=" + cmd, "--set", "ipc.evt_endpoint=" + evt],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=REPO)
    lines = []
    try:
        for line in proc.stdout:
            lines.append(line)
            if "backends:" in line:
                break
        if "zmq=yes" not in "".join(lines):
            pytest.skip("sw-reflex built without ZeroMQ")
        beeps = []
        client = ReflexClient(cmd, evt, on_beep=beeps.append, context=zmq.Context())
        try:
            rtt = _ping_until_ok(client)
            assert rtt is not None and rtt < 0.05, "no pong from sw-reflex"
            assert client.send_alert(2, wav="/nonexistent/x.wav") is True   # reflex logs + skips it
            assert _wait(lambda: client.latest_range("sonar") is not None, 3.0)
            # built-in front-mode timeline (D51): the door ahead crosses 1.5 m at ~2.7 s -> sonar beep
            assert _wait(lambda: any(b.get("sensor") == "sonar" for b in beeps), 5.0)
        finally:
            client.close()
    finally:
        proc.terminate()
        out, _ = proc.communicate(timeout=5)
        lines.append(out or "")
    log = "".join(lines)
    assert "wav '/nonexistent/x.wav' not playable" in log


def test_beeps_command():
    from ipc import protocol as p
    assert p.beeps(False) == {"type": "beeps", "on": False}
    import pytest as _pt
    with _pt.raises(p.ProtocolError):
        p.validate_command({"type": "beeps", "on": "off"})
