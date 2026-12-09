"""Speech gate: keeps the microphone from hearing SightWise itself (speaker setup, D52).

The problem it solves (seen on the Pi, 2026-12-09): with a loud Bluetooth speaker, the mic picks up
the system's own voice. "Outdoor mode." was heard as the command "outdoor", and the unknown-command
reply "Please say that again." contains "say that again" - itself a command - so the system kept
answering itself and the user never got a turn.

Two defences, both fed by the alert sinks every time something is sent to the speaker:

  1. Deaf window. note(text, duration) extends "busy until" = when the speaker will be quiet again,
     plus TAIL_S for the Bluetooth delay (~0.2-0.3 s) and room echo. Microphone drops all audio while
     is_deaf() is true. Items queue one after another in the player, so a new item starts when the
     previous one ends, not now.
  2. Echo filter. is_echo(heard) is true when every word the recogniser heard appears in something
     SightWise said in the last ECHO_WINDOW_S seconds. Catches the leftovers the deaf window misses
     (a sentence that played later than we estimated, an announcement we could not time).

3. Busy flag (2026-12-10, latency): while Whisper transcribes, Piper renders or the LLM answers,
   `with GATE.busy():` is held and the perception thread skips frames (config.PAUSE_DETECTION_FOR_SPEECH).
   The Pi has 4 cores; YOLO, Whisper and Piper fighting over sw-main's three made each of them
   1.5-2x slower (Whisper 3.8 s with YOLO running, 2.0-2.7 s without). The C++ range-sensor
   beeps are another process on core 3 and never pause.

One module-level instance, GATE, shared by the sinks, the microphone and the assistant.
Time comes from an injectable clock so tests need no sleeping.
"""
import contextlib
import re
import threading
import time
from collections import deque

TAIL_S = 1.0          # extra deafness after the speaker should be quiet (Bluetooth delay + echo)
ECHO_WINDOW_S = 6.0   # how long after it was said a sentence can still come back as an echo
BEEP_S = 0.4          # reflex beeps last 0.27-0.36 s


def words(text):
    """Lowercase words without punctuation: "Please say that again." -> ["please", "say", "that", "again"]."""
    return re.findall(r"[a-z0-9']+", str(text).lower())


class SpeechGate:
    def __init__(self, clock=time.monotonic, tail_s=TAIL_S, echo_window_s=ECHO_WINDOW_S):
        self._clock = clock
        self.tail_s = tail_s
        self.echo_window_s = echo_window_s
        self._lock = threading.Lock()
        self._quiet_at = 0.0           # when the speaker should be silent again (without the tail)
        self._said = deque(maxlen=20)  # (end time, set of words) of recent outputs
        self._busy = 0                 # nested count of speech jobs running (Whisper / Piper / LLM)

    def note(self, text, duration_s):
        """Something was sent to the speaker: `text` (may be empty for beeps), lasting duration_s."""
        now = self._clock()
        with self._lock:
            start = max(now, self._quiet_at)      # queued behind whatever is still playing
            self._quiet_at = start + max(0.0, duration_s)
            w = set(words(text))
            if w:
                self._said.append((self._quiet_at, w))

    def is_deaf(self):
        """True while the speaker is (probably) playing, plus the tail."""
        with self._lock:
            return self._clock() < self._quiet_at + self.tail_s

    @contextlib.contextmanager
    def busy(self):
        """Mark a speech job (Whisper, Piper, LLM) as running; perception pauses meanwhile."""
        with self._lock:
            self._busy += 1
        try:
            yield
        finally:
            with self._lock:
                self._busy -= 1

    def is_busy(self):
        return self._busy > 0

    def is_echo(self, heard):
        """True if every heard word was in something said that ended less than echo_window_s ago."""
        hw = words(heard)
        if not hw:
            return False
        now = self._clock()
        with self._lock:
            return any(now - end < self.echo_window_s and all(x in said for x in hw)
                       for end, said in self._said)


GATE = SpeechGate()
