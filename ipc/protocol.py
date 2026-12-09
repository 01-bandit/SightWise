"""Message builders and validators for the sw-reflex protocol (JSON over ZeroMQ).

What: one function per message type. Builders return a dict (call encode() to get
the UTF-8 bytes to send); validators check a decoded dict and raise
ProtocolError with a readable reason.

Why: sw-reflex rejects malformed commands silently (it only logs them), so we
validate on the Python side BEFORE sending - a typo then fails loudly in the
caller's test instead of producing silence on the glasses. Events from reflex
are validated too, so a protocol mismatch shows up as an error, not as a
KeyError deep inside the world model.

The contract (must match reflex/src/core/protocol.h):

Commands  Python PUSH -> reflex PULL   ipc:///tmp/sw-reflex-cmd
  {"type":"alert","priority":1|2,"clip":"<phrase_id>" | "wav":"/abs/path.wav",
   "ttl_ms":1500,"t":<time.time()>}
  {"type":"mute","on":true|false}          mutes P1/P2 only, never P0 beeps
  {"type":"beeps","on":true|false}         range-sensor beeps on/off ("safety off"); sw-reflex starts with them on, sw-main
                                           sends off at start-up when config.SAFETY_AT_START is False
  {"type":"recalibrate"}                   redo the HC-SR04 floor baseline
  {"type":"ping","id":<int>}

Events    reflex PUB -> Python SUB     ipc:///tmp/sw-reflex-evt
  {"type":"range","sensor":"tof_left"|"tof_right"|"sonar","mm":<int|null>,"t":<float>}
  {"type":"floor","state":"ok"|"drop"|"obstacle"|"unknown",
   "baseline_mm":<int|null>,"delta_mm":<int|null>,"t":<float>}
  {"type":"beep","sensor":...,"mm":<int|null>,"t":<float>}
  {"type":"pong","id":<int>,"t":<float>}

Priorities: P0 = reflex's own beeps (internal, cannot be sent from Python),
P1 = hazard, P2 = info. A higher priority interrupts a lower one; an alert older
than ttl_ms when it would start is dropped.
"""

import json
import re
import time

CMD_ENDPOINT = "ipc:///tmp/sw-reflex-cmd"
EVT_ENDPOINT = "ipc:///tmp/sw-reflex-evt"

PRIORITY_HAZARD = 1
PRIORITY_INFO = 2
DEFAULT_TTL_MS = 1500

SENSORS = ("tof_left", "tof_right", "sonar")
FLOOR_STATES = ("ok", "drop", "obstacle", "unknown")

# Same rule as is_safe_clip_id() in protocol.cpp: relative, no "..", safe chars.
_CLIP_RE = re.compile(r"^[A-Za-z0-9_\-/.]{1,200}$")


class ProtocolError(ValueError):
    """A message does not follow the sw-reflex protocol."""


def _is_int(v):
    # bool is a subclass of int in Python; True must not count as an integer here.
    return isinstance(v, int) and not isinstance(v, bool)


def _is_number(v):
    return (isinstance(v, (int, float))) and not isinstance(v, bool)


def is_safe_clip_id(clip):
    return (isinstance(clip, str) and bool(_CLIP_RE.match(clip))
            and not clip.startswith(("/", ".")) and ".." not in clip)


# ---------------------------------------------------------------- commands

def alert(priority, clip=None, wav=None, ttl_ms=DEFAULT_TTL_MS, t=None):
    """Build an alert command. Exactly one of clip / wav must be given."""
    msg = {"type": "alert", "priority": priority, "ttl_ms": ttl_ms,
           "t": time.time() if t is None else t}
    if clip is not None:
        msg["clip"] = clip
    if wav is not None:
        msg["wav"] = wav
    validate_command(msg)
    return msg


def mute(on):
    msg = {"type": "mute", "on": on}
    validate_command(msg)
    return msg


def beeps(on):
    msg = {"type": "beeps", "on": on}
    validate_command(msg)
    return msg


def recalibrate():
    return {"type": "recalibrate"}


def ping(ping_id):
    msg = {"type": "ping", "id": ping_id}
    validate_command(msg)
    return msg


def validate_command(msg):
    """Raise ProtocolError unless msg is a valid command dict."""
    if not isinstance(msg, dict):
        raise ProtocolError("command must be a dict")
    kind = msg.get("type")
    if kind == "alert":
        pr = msg.get("priority")
        if not _is_int(pr) or pr not in (PRIORITY_HAZARD, PRIORITY_INFO):
            raise ProtocolError("alert.priority must be 1 (hazard) or 2 (info)")
        clip, wav = msg.get("clip"), msg.get("wav")
        if (clip is None) == (wav is None):
            raise ProtocolError("alert needs exactly one of 'clip' or 'wav'")
        if clip is not None and not is_safe_clip_id(clip):
            raise ProtocolError("alert.clip must be a safe relative phrase id: %r" % (clip,))
        if wav is not None and not (isinstance(wav, str) and wav.startswith("/")):
            raise ProtocolError("alert.wav must be an absolute path")
        ttl = msg.get("ttl_ms", DEFAULT_TTL_MS)
        if not _is_number(ttl) or not 0 < ttl <= 600000:
            raise ProtocolError("alert.ttl_ms must be a positive number of ms")
        if "t" in msg and (not _is_number(msg["t"]) or msg["t"] < 0):
            raise ProtocolError("alert.t must be a time.time() float")
    elif kind == "mute":
        if not isinstance(msg.get("on"), bool):
            raise ProtocolError("mute.on must be True or False")
    elif kind == "beeps":
        if not isinstance(msg.get("on"), bool):
            raise ProtocolError("beeps.on must be True or False")
    elif kind == "recalibrate":
        pass
    elif kind == "ping":
        if not _is_int(msg.get("id")):
            raise ProtocolError("ping.id must be an int")
    else:
        raise ProtocolError("unknown command type %r" % (kind,))
    return msg


# ---------------------------------------------------------------- events

def _opt_int(v):
    return v is None or _is_int(v)


def validate_event(msg):
    """Raise ProtocolError unless msg is a valid event dict from sw-reflex."""
    if not isinstance(msg, dict):
        raise ProtocolError("event must be a JSON object")
    kind = msg.get("type")
    if not _is_number(msg.get("t")):
        raise ProtocolError("event.t must be a number")
    if kind in ("range", "beep"):
        if msg.get("sensor") not in SENSORS:
            raise ProtocolError("%s.sensor must be one of %s" % (kind, SENSORS))
        if not _opt_int(msg.get("mm")) or "mm" not in msg:
            raise ProtocolError("%s.mm must be an int or null" % kind)
    elif kind == "floor":
        if msg.get("state") not in FLOOR_STATES:
            raise ProtocolError("floor.state must be one of %s" % (FLOOR_STATES,))
        for key in ("baseline_mm", "delta_mm"):
            if key not in msg or not _opt_int(msg[key]):
                raise ProtocolError("floor.%s must be an int or null" % key)
    elif kind == "pong":
        if not _is_int(msg.get("id")):
            raise ProtocolError("pong.id must be an int")
    else:
        raise ProtocolError("unknown event type %r" % (kind,))
    return msg


# Event builders: used by tests and by fake publishers (reflex builds the real ones).

def range_event(sensor, mm, t=None):
    return validate_event({"type": "range", "sensor": sensor, "mm": mm,
                           "t": time.time() if t is None else t})


def floor_event(state, baseline_mm, delta_mm, t=None):
    return validate_event({"type": "floor", "state": state, "baseline_mm": baseline_mm,
                           "delta_mm": delta_mm, "t": time.time() if t is None else t})


def beep_event(sensor, mm, t=None):
    return validate_event({"type": "beep", "sensor": sensor, "mm": mm,
                           "t": time.time() if t is None else t})


def pong_event(ping_id, t=None):
    return validate_event({"type": "pong", "id": ping_id, "t": time.time() if t is None else t})


# ---------------------------------------------------------------- wire format

def encode(msg):
    """dict -> compact UTF-8 JSON bytes (what goes on the socket)."""
    return json.dumps(msg, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def decode(data):
    """UTF-8 JSON bytes -> dict. Raises ProtocolError on bad JSON."""
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ProtocolError("bad JSON: %s" % e) from e
