"""Alert output layer (plan Phase 5, decision D1: one owner of the speaker).

Every sound SightWise makes goes through an AlertSink object:
    sink.say(phrase_id, priority, ttl_ms)   play a pre-rendered catalog clip (modules/speech/phrases.py)
    sink.say_text(text, priority)            speak free text (OCR result, navigation, chat replies)

Priorities (same numbers as the IPC protocol): 1 = hazard, 2 = info / replies. Priority 0 = beeps,
which only the C++ sw-reflex makes.

Two implementations:
  * ReflexSink: the C++ sw-reflex process is running and owns the headphones. We only send it
    messages ("play clip chair_ahead_close at priority 1"). Free text is rendered sentence by sentence
    to temporary WAVs with Piper (modules/alerts/tts.py) and the reflex is told to play each file.
  * LocalSink: no reflex (laptop, or the reflex crashed). We play audio ourselves with `aplay`, in our
    own worker thread, with the same rules the reflex uses:
        - a priority queue, so a hazard (P1) waiting in line goes before a reply (P2);
        - P1 interrupts a P2 that is already playing (we kill the aplay process);
        - stale drop: an alert that waited longer than its ttl is thrown away, because "chair ahead"
          said 3 seconds late is wrong and confusing.
    Free text is split into sentences: sentence 1 starts playing while sentence 2 is still being
    synthesised by Piper in a helper thread, so long answers start sooner.

make_sink() picks ReflexSink if the reflex answers a ping, else LocalSink.
"""

import heapq
import itertools
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import wave
from collections import deque
from pathlib import Path

import config
from modules.alerts.speech_gate import GATE
from modules.speech import phrases


def wav_duration_s(path) -> float:
    """Length of a WAV file in seconds (frames / sample rate)."""
    try:
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except (OSError, EOFError, wave.Error, ZeroDivisionError):
        return 0.0


def render_speech(text, path) -> bool:
    """Text -> WAV with the runtime TTS (Piper, espeak-ng as last resort). See modules/alerts/tts.py."""
    from modules.alerts import tts
    return tts.render(text, path)


def render_cacheable(text, path) -> bool:
    """Piper only: what goes into the sentence cache (an espeak fallback is never cached)."""
    from modules.alerts import tts
    return tts.render_piper(text, path)


def split_sentences(text):
    from modules.alerts.tts import split_sentences as _split
    return _split(text)


class AlertSink:
    """Interface. Both methods return quickly (they queue or send); they never wait for the audio,
    except say_text(..., wait=True), which the command loop uses so the microphone stays paused
    while SightWise is talking."""

    def say(self, phrase_id: str, priority: int = 2, ttl_ms: int = config.HAZARD_TTL_MS) -> bool:
        raise NotImplementedError

    def say_text(self, text: str, priority: int = 2, wait: bool = False, ttl_ms: int | None = None) -> bool:
        raise NotImplementedError

    def mute(self, on: bool):
        pass

    def close(self):
        pass


# ------------------------------------------------------------------------------------------------
# ReflexSink: the C++ reflex plays everything
# ------------------------------------------------------------------------------------------------

class ReflexSink(AlertSink):
    name = "reflex"

    def __init__(self, client, clips_dir=None):
        self.client = client                      # ipc.reflex_client.ReflexClient
        self.clips_dir = Path(clips_dir or config.CLIPS_DIR)
        self._tmpdir = Path(tempfile.mkdtemp(prefix="sw_tts_"))
        self._recent_wavs = deque()               # temp files we created, oldest first
        self._n = itertools.count()

    def say(self, phrase_id, priority=2, ttl_ms=config.HAZARD_TTL_MS):
        print(f"[ALERT P{priority}] {phrase_id}: {phrases.PHRASES.get(phrase_id, '?')!r} -> reflex")
        clip = self.clips_dir / f"{phrase_id}.wav"
        if clip.exists():
            # The reflex finds data/clips/<clip>.wav itself; we only send the ID.
            ok = bool(self.client.send_alert(priority, clip=phrase_id, ttl_ms=ttl_ms))
            if ok:   # keep the mic deaf while it plays (speech_gate.py)
                GATE.note(phrases.PHRASES.get(phrase_id, ""), self._clip_seconds(clip))
            return ok
        # No clip rendered for this ID (catalog changed, clips not regenerated): speak the text live.
        return self.say_text(phrases.PHRASES.get(phrase_id, phrase_id), priority, ttl_ms=ttl_ms)

    def say_text(self, text, priority=2, wait=False, ttl_ms=None):
        if not text:
            return False
        print(f"[SPEAK P{priority}] {text!r} -> reflex")
        ok, total_s = False, 0.0
        # One WAV per sentence, each sent as soon as it is ready: the reflex starts playing sentence 1
        # while we synthesise sentence 2 (same priority = played in order).
        from modules.alerts import tts
        for sentence in split_sentences(text):
            path = tts.cached(sentence, render_fn=render_cacheable)   # cache hit = no Piper at all
            if path is None:
                continue
            # Free text is not urgent and can be long: give it a generous ttl so it is not dropped.
            sent = bool(self.client.send_alert(priority, wav=str(path), ttl_ms=ttl_ms or 30000))
            ok = sent or ok
            dur = wav_duration_s(path)
            total_s += dur
            if sent:
                GATE.note(sentence, dur)          # mic stays deaf while this sentence plays
        if wait and ok:
            time.sleep(total_s)                   # we can't see the reflex's playback, so wait its length
        return ok

    def _clip_seconds(self, path):
        """Clip length, read once per clip (the 260 clips never change while running)."""
        cache = self.__dict__.setdefault("_clip_len", {})
        if path not in cache:
            cache[path] = wav_duration_s(path)
        return cache[path]

    def _remember(self, path):
        # Keep the last 20 temp WAVs (the reflex may still be playing one); delete older ones.
        self._recent_wavs.append(path)
        while len(self._recent_wavs) > 20:
            try:
                os.remove(self._recent_wavs.popleft())
            except OSError:
                pass

    def mute(self, on):
        self.client.mute(on)

    def close(self):
        shutil.rmtree(self._tmpdir, ignore_errors=True)


# ------------------------------------------------------------------------------------------------
# LocalSink: no reflex, play with aplay ourselves
# ------------------------------------------------------------------------------------------------

class _Item:
    """One thing waiting to be played."""

    def __init__(self, priority, kind, payload, deadline, label):
        self.priority = priority     # 1 hazard, 2 info
        self.kind = kind             # "clip" (payload = phrase id) or "text" (payload = sentence)
        self.payload = payload
        self.deadline = deadline     # time.monotonic() after which it is stale, or None = never
        self.label = label
        self.done = threading.Event()   # set when played, dropped or interrupted (for wait=True)


class LocalSink(AlertSink):
    name = "local"

    def __init__(self, clips_dir=None, audio_device=None, play_cmd=None, popen=subprocess.Popen,
                 render_fn=None, silent=False):
        """
        play_cmd:  list for the player, default ["aplay", "-q"] (+ "-D device" if configured)
        popen:     injectable process starter, so unit tests can use fake players
        render_fn: text -> WAV renderer, default Piper (espeak-ng last resort)
        silent:    log everything but play nothing (unattended laptop runs)
        """
        self.clips_dir = Path(clips_dir or config.CLIPS_DIR)
        device = audio_device if audio_device is not None else config.AUDIO_DEVICE
        self.play_cmd = play_cmd or (["aplay", "-q"] + (["-D", device] if device else []))
        self.popen = popen
        self.render_fn = render_fn or render_speech
        self.silent = silent
        self.muted = False

        self._heap = []                       # heap of (priority, sequence, item): lowest first
        self._seq = itertools.count()         # tie-breaker: same priority -> first come, first served
        self._cv = threading.Condition()      # protects _heap and wakes the worker
        self._current = None                  # item playing now
        self._interrupt = threading.Event()   # set to cut the current playback short
        self._closed = False
        self._tmpdir = Path(tempfile.mkdtemp(prefix="sw_tts_"))
        self.log = []                         # (time, event, label): what happened, for tests and logs

        self._thread = threading.Thread(target=self._worker, name="LocalSink", daemon=True)
        self._thread.start()

    # ---- public API ------------------------------------------------------------------------------

    def say(self, phrase_id, priority=2, ttl_ms=config.HAZARD_TTL_MS):
        label = f"{phrase_id}: {phrases.PHRASES.get(phrase_id, '?')!r}"
        print(f"[ALERT P{priority}] {label}")
        return self._put(_Item(priority, "clip", phrase_id, self._deadline(ttl_ms), label))

    def say_text(self, text, priority=2, wait=False, ttl_ms=None):
        if not text:
            return False
        print(f"[SPEAK P{priority}] {text!r}")
        item = _Item(priority, "text", text, self._deadline(ttl_ms), repr(text))
        ok = self._put(item)
        if ok and wait:
            item.done.wait(timeout=60)
        return ok

    def mute(self, on):
        self.muted = bool(on)

    def close(self):
        with self._cv:
            self._closed = True
            self._cv.notify_all()
        self._interrupt.set()
        self._thread.join(timeout=2)
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def idle(self) -> bool:
        """True when nothing is playing or waiting (tests use this)."""
        with self._cv:
            return not self._heap and self._current is None

    # ---- internals -------------------------------------------------------------------------------

    @staticmethod
    def _deadline(ttl_ms):
        return None if ttl_ms is None else time.monotonic() + ttl_ms / 1000.0

    def _put(self, item):
        if self._closed:
            return False
        with self._cv:
            heapq.heappush(self._heap, (item.priority, next(self._seq), item))
            # A hazard must not wait behind a reply: cut the reply short (P1 interrupts P2).
            if self._current is not None and item.priority < self._current.priority:
                self._interrupt.set()
            self._cv.notify()
        return True

    def _worker(self):
        while True:
            with self._cv:
                while not self._heap and not self._closed:
                    self._cv.wait()
                if self._closed:
                    return
                _, _, item = heapq.heappop(self._heap)
                # Stale drop: the moment for this alert has passed.
                if item.deadline is not None and time.monotonic() > item.deadline:
                    self._record("dropped-stale", item)
                    item.done.set()
                    continue
                self._current = item
                self._interrupt.clear()
            try:
                self._play(item)
            except Exception as e:                    # never let one bad clip kill the audio thread
                print(f"[SINK] playback failed: {e}")
            finally:
                with self._cv:
                    self._current = None
                item.done.set()

    def _play(self, item):
        if item.kind == "clip":
            path = self.clips_dir / f"{item.payload}.wav"
            if path.exists():
                self._play_file(path, item)
                return
            text = phrases.PHRASES.get(item.payload, item.payload)   # clip not rendered: live TTS
        else:
            text = item.payload
        self._play_text(text, item)

    def _play_text(self, text, item):
        """Synthesise sentence by sentence in a helper thread and play each WAV as soon as it exists."""
        ready = queue.Queue()                     # WAV paths (None = render failed, END = finished)
        END = object()

        def producer():
            for sentence in split_sentences(text) or [text]:
                if self._interrupt.is_set():
                    break
                ready.put(self._render(sentence))
            ready.put(END)

        threading.Thread(target=producer, name="TTS", daemon=True).start()
        while True:
            path = ready.get()
            if path is END:
                return
            if path is None:
                self._record("render-failed", item)
                continue
            if not self._play_file(path, item):   # interrupted: drop the rest of the text
                return

    def _play_file(self, path, item) -> bool:
        """Play one WAV. Returns False if a higher-priority alert interrupted it."""
        if self.silent or self.muted:
            self._record("logged", item)
            return True
        self._record("playing", item)
        text = phrases.PHRASES.get(item.payload, "") if item.kind == "clip" else item.payload
        GATE.note(text, wav_duration_s(path))      # mic stays deaf while it plays (speech_gate.py)
        proc = self.popen(self.play_cmd + [str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Poll instead of proc.wait(), so an interrupt can stop the playback within ~20 ms.
        while proc.poll() is None:
            if self._interrupt.is_set():
                proc.terminate()
                self._record("interrupted", item)
                return False
            time.sleep(0.02)
        return True

    def _render(self, text):
        path = self._tmpdir / f"t{next(self._seq)}.wav"
        return path if self.render_fn(text, path) else None

    def _record(self, event, item):
        self.log.append((time.monotonic(), event, item.label))
        if event != "playing":
            print(f"[SINK] {event}: {item.label}")


# ------------------------------------------------------------------------------------------------
# Factory
# ------------------------------------------------------------------------------------------------

def make_sink(use_reflex=True, silent=False, ping_timeout_s=0.5, wait_s=None):
    """Return (sink, reflex_client_or_None).

    The reflex client is imported lazily: on the laptop (or before ipc/ exists) the import or the
    ping fails and we fall back to LocalSink, so the app always has a voice.

    wait_s: keep pinging for this long before giving up (default config.REFLEX_WAIT_S: 20 s on the
    Pi, 0 elsewhere). At boot both services start together; a single ping sent while sw-reflex was
    still starting (or before the ZeroMQ subscription was connected) went unanswered and sw-main
    ran the whole session on local audio, without the reflex and without frame logging (seen on
    the Pi, 2026-12-09).
    """
    if use_reflex:
        try:
            from ipc.reflex_client import ReflexClient
            client = ReflexClient()
            wait_s = config.REFLEX_WAIT_S if wait_s is None else wait_s
            deadline = time.monotonic() + wait_s
            rtt = client.ping(ping_timeout_s)
            while rtt is None and time.monotonic() < deadline:
                rtt = client.ping(ping_timeout_s)       # same client: its subscription is connected by now
            if rtt is not None:
                print(f"[SINK] sw-reflex answered in {rtt * 1000:.1f} ms: alerts go to the reflex")
                return ReflexSink(client), client
            print("[SINK] sw-reflex did not answer the ping")
            if hasattr(client, "close"):
                client.close()
        except Exception as e:                        # ImportError, connection errors, ...
            print(f"[SINK] sw-reflex unavailable ({type(e).__name__}: {e})")
    print("[SINK] Using local audio (aplay; Piper for free text)" + (" in silent mode" if silent else ""))
    return LocalSink(silent=silent), None
