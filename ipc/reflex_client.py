"""ReflexClient: the Python side's connection to sw-reflex (C++).

What: send alerts / mute / recalibrate / ping commands to sw-reflex, and receive
its range / floor / beep / pong events in a background thread.

Why: sw-reflex owns the speaker and the range sensors (decision D31). Python
code (perception, voice, world model) must never block on it and must keep
working if it is not running - a crashed reflex must not take the camera
pipeline down with it. So:
  * every send is non-blocking (zmq.NOBLOCK) and returns True/False;
  * nothing here raises into the caller; failures are logged ONCE until a
    send succeeds again (no log spam at 10 alerts/s);
  * events arrive on a daemon thread that calls your callbacks and stores the
    latest value of each kind for polling (latest_range("tof_left") etc.).

How (ZeroMQ):
  commands: PUSH socket connected to ipc:///tmp/sw-reflex-cmd (reflex binds PULL).
    ZMQ_IMMEDIATE=1 means "only queue to peers that are really connected", so
    when reflex is down send(NOBLOCK) fails at once with zmq.Again instead of
    piling alerts into a queue that would all play, stale, when reflex returns.
  events: SUB socket connected to ipc:///tmp/sw-reflex-evt, subscribed to
    everything (b""). ZeroMQ reconnects automatically if reflex restarts.

Usage:
    from ipc.reflex_client import ReflexClient
    rc = ReflexClient(on_floor=lambda ev: print(ev["state"]))
    rc.send_alert(1, clip="car_left")          # hazard
    rc.send_alert(2, wav="/tmp/tts_123.wav")   # info
    rc.ping(0.5)                               # -> round trip in seconds, or None
    rc.close()
"""

import itertools
import logging
import threading
import time

import zmq

from ipc import protocol

log = logging.getLogger("sightwise.reflex_client")


class ReflexClient:
    def __init__(self, cmd_endpoint=protocol.CMD_ENDPOINT, evt_endpoint=protocol.EVT_ENDPOINT,
                 on_range=None, on_floor=None, on_beep=None, context=None, start=True):
        self.cmd_endpoint = cmd_endpoint
        self.evt_endpoint = evt_endpoint
        self.on_range = on_range
        self.on_floor = on_floor
        self.on_beep = on_beep

        self._ctx = context or zmq.Context.instance()
        self._push = None
        self._push_lock = threading.Lock()   # sockets are not thread-safe
        self._send_failed = False            # "log once" flag
        self._stop = threading.Event()
        self._thread = None

        self._state_lock = threading.Lock()
        self._latest_range = {}              # sensor -> last range event
        self._latest_floor = None
        self._latest_beep = None
        self._pending_pings = {}             # id -> [threading.Event, pong time]
        self._ping_ids = itertools.count(1)
        self.bad_events = 0

        if start:
            self.start()

    # ------------------------------------------------------------ lifecycle
    def start(self):
        """Create the sockets and start the event thread. Never raises."""
        try:
            push = self._ctx.socket(zmq.PUSH)
            push.setsockopt(zmq.LINGER, 0)       # close() never waits for unsent alerts
            push.setsockopt(zmq.IMMEDIATE, 1)    # fail fast when reflex is not connected
            push.setsockopt(zmq.SNDHWM, 100)
            push.connect(self.cmd_endpoint)
            self._push = push
        except zmq.ZMQError as e:
            log.error("reflex command socket failed: %s", e)
            self._push = None
        self._stop.clear()
        self._thread = threading.Thread(target=self._event_loop, name="ReflexEvents", daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
        with self._push_lock:
            if self._push is not None:
                self._push.close(0)
                self._push = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ------------------------------------------------------------ commands
    def send_alert(self, priority, clip=None, wav=None, ttl_ms=protocol.DEFAULT_TTL_MS):
        """Queue a spoken alert (priority 1 = hazard, 2 = info). Returns True if handed to reflex."""
        try:
            msg = protocol.alert(priority, clip=clip, wav=wav, ttl_ms=ttl_ms)
        except protocol.ProtocolError as e:
            log.error("invalid alert not sent: %s", e)
            return False
        return self._send(msg)

    def mute(self, on):
        """Mute/unmute P1+P2 speech. Reflex's P0 beeps are never muted."""
        try:
            return self._send(protocol.mute(bool(on)))
        except protocol.ProtocolError as e:
            log.error("invalid mute: %s", e)
            return False

    def set_beeps(self, on):
        """Range-sensor beeps on/off (voice: "safety on" / "safety off"). Sensors keep logging."""
        try:
            return self._send(protocol.beeps(bool(on)))
        except protocol.ProtocolError as e:
            log.error("invalid beeps command: %s", e)
            return False

    def recalibrate(self):
        """Ask reflex to re-measure the floor baseline (user must stand still ~2 s)."""
        return self._send(protocol.recalibrate())

    def ping(self, timeout_s=1.0):
        """Round-trip time to reflex in seconds, or None if no pong within timeout_s."""
        ping_id = next(self._ping_ids)
        done = threading.Event()
        with self._state_lock:
            self._pending_pings[ping_id] = [done, None]
        t0 = time.monotonic()
        try:
            if not self._send(protocol.ping(ping_id)):
                return None
            if not done.wait(timeout_s):
                return None
            with self._state_lock:
                return self._pending_pings[ping_id][1] - t0
        finally:
            with self._state_lock:
                self._pending_pings.pop(ping_id, None)

    def _send(self, msg):
        data = protocol.encode(msg)
        with self._push_lock:
            if self._push is None:
                self._log_send_failure("command socket not available")
                return False
            try:
                self._push.send(data, zmq.NOBLOCK)
            except zmq.Again:
                self._log_send_failure("sw-reflex not reachable at %s (is it running?)" % self.cmd_endpoint)
                return False
            except zmq.ZMQError as e:
                self._log_send_failure("send failed: %s" % e)
                return False
        if self._send_failed:
            log.info("sw-reflex reachable again")
            self._send_failed = False
        return True

    def _log_send_failure(self, why):
        if not self._send_failed:   # log once per outage, not once per alert
            log.warning(why)
            self._send_failed = True

    # ------------------------------------------------------------ latest values
    def latest_range(self, sensor):
        """Last range event dict for 'tof_left' / 'tof_right' / 'sonar', or None."""
        with self._state_lock:
            return self._latest_range.get(sensor)

    def latest_floor(self):
        with self._state_lock:
            return self._latest_floor

    def latest_beep(self):
        with self._state_lock:
            return self._latest_beep

    # ------------------------------------------------------------ event thread
    def _event_loop(self):
        try:
            sub = self._ctx.socket(zmq.SUB)
            sub.setsockopt(zmq.LINGER, 0)
            sub.setsockopt(zmq.SUBSCRIBE, b"")   # all event types
            sub.connect(self.evt_endpoint)
        except zmq.ZMQError as e:
            log.error("reflex event socket failed: %s", e)
            return
        poller = zmq.Poller()
        poller.register(sub, zmq.POLLIN)
        try:
            while not self._stop.is_set():
                # 100 ms poll: notices close() quickly without busy-waiting
                if not dict(poller.poll(100)).get(sub):
                    continue
                while True:   # drain everything that arrived
                    try:
                        data = sub.recv(zmq.NOBLOCK)
                    except zmq.Again:
                        break
                    self._handle_event(data)
        finally:
            sub.close(0)

    def _handle_event(self, data):
        try:
            ev = protocol.validate_event(protocol.decode(data))
        except protocol.ProtocolError as e:
            self.bad_events += 1
            if self.bad_events == 1:
                log.warning("bad event from sw-reflex: %s", e)
            return
        kind = ev["type"]
        callback = None
        with self._state_lock:
            if kind == "range":
                self._latest_range[ev["sensor"]] = ev
                callback = self.on_range
            elif kind == "floor":
                self._latest_floor = ev
                callback = self.on_floor
            elif kind == "beep":
                self._latest_beep = ev
                callback = self.on_beep
            elif kind == "pong":
                pending = self._pending_pings.get(ev["id"])
                if pending is not None:
                    pending[1] = time.monotonic()
                    pending[0].set()
        if callback is not None:
            try:
                callback(ev)
            except Exception:  # a bug in a callback must not kill the event thread
                log.exception("reflex %s callback raised", kind)
