"""Perception thread (plan Phase 3 inside the app, step 7.1): camera -> detector -> tracker -> hazard scorer.

What it does, in a loop, in its own thread:
  1. take the NEWEST camera frame (older ones are skipped, see sources.py);
  2. run the YOLO detector on it (modules/perception/detector.py);
  3. update the tracker, which links boxes over time into objects with IDs (tracker.py);
  4. let the hazard scorer decide whether any object is worth a warning now (hazard.py);
  5. for each hazard event, ask the alert sink to play the matching catalog clip, e.g.
     sink.say("chair_ahead_close", priority=1, ttl_ms=1500).

Why a thread of its own: warnings must keep coming while the user is doing something else (reading
text, navigating, chatting). Nothing in the command path ever waits for this loop or stops it; only
stop() at system shutdown does (D4, D17).

"What is in front of me?" / "is there a ...?" (describe(), find()) run ONE fresh detection on the newest
frame (~0.3 s, no confirmation wait) and merge it with every track seen in the last 5 s (2026-12-10).

Mode switch (indoor/outdoor): set_mode() only records the wish; the loop swaps the YOLO model between
two frames, so a model is never replaced while it is in the middle of a detection.
"""

import threading
import time
from collections import deque

from modules.perception import classes
from modules.perception.detector import Detector, keep
from modules.perception.hazard import Geometry, HazardScorer, hazard_score
from modules.perception.provisional import provisional_hazard_score
from modules.speech import phrases

import config


def pick_score_fn():
    """The one place that decides which hazard score formula is used.

    hazard_score() in hazard.py is left for Hammad to write (TODO(human)). Until it is written it
    raises NotImplementedError; then we use the provisional stand-in and say so once in the log.
    """
    try:
        hazard_score(1.0, 2.0, 0.0, "ahead")      # probe call with ordinary values
        return hazard_score
    except NotImplementedError:
        print("[PERCEPTION] WARNING: hazard_score() is not written yet (TODO(human)); "
              "using provisional_hazard_score() from modules/perception/provisional.py")
        return provisional_hazard_score


def default_model_loader(mode):
    """Load the YOLO detection model for 'indoor' or 'outdoor' (paths from core/model_manager.py)."""
    from ultralytics import YOLO
    from core.model_manager import VisionManager
    from modules.perception.detector import cap_ncnn_threads
    cap_ncnn_threads()
    print(f"[PERCEPTION] Loading {mode} model: {VisionManager.MODELS[mode]}")
    return YOLO(VisionManager.MODELS[mode], task="detect")


NOTHING_CLEAR_M = 3.0      # no ultrasonic echo nearer than this = "the way ahead is clear for about 3 metres"


def _say_distance(d):
    """1.73 -> 'about 1.5 metres' (rounded to half a metre: finer is false precision)."""
    if d is None:
        return None
    r = max(0.5, round(d * 2) / 2)
    return f"about {r:g} metre" + ("" if r == 1 else "s")


class PerceptionEngine:
    def __init__(self, source, sink, mode="indoor", cam_height_m=None, tilt_deg=None,
                 model_loader=default_model_loader, score_fn=None, tracker_factory=None):
        from modules.perception.tracker import Tracker
        self.source = source
        self.sink = sink
        self.model_loader = model_loader
        self.cam_height_m = cam_height_m
        self.tilt_deg = tilt_deg
        self.score_fn = score_fn or pick_score_fn()
        self.tracker_factory = tracker_factory or (lambda: Tracker(min_hits=config.TRACK_MIN_HITS))

        self.mode = None                  # mode of the model that is loaded now
        self._pending_mode = mode         # mode asked for; applied by the loop before the next frame
        self.detector = None
        self.tracker = self.tracker_factory()
        self.scorer = None                # built on the first frame (geometry needs the frame size)

        self._lock = threading.Lock()     # protects the snapshot and the pending mode
        self._snapshot = []               # list of dicts describing the current confirmed tracks
        self._snapshot_time = None        # time.monotonic() of the last processed frame
        self.last_frame = None            # for the optional --display window
        self.floor_state = "unknown"      # from the reflex floor monitor (HC-SR04), if running
        self.events = deque(maxlen=200)   # recent hazard events (for logs and tests)
        self.on_frame = None              # optional callback(frame, t_mono) per processed frame (FrameLogger)
        self._front = (None, -1e9)        # (metres or None, time.monotonic()) of the last front ultrasonic reading
        self.speak_distances = True       # False after "safety off": say "Person ahead.", no metres / "close"
        self._recent = {}                 # track id -> (snapshot entry, time last seen), DESCRIBE_MEMORY_S
        self._detect_lock = threading.Lock()  # one detector call at a time (perception + on-request scans)

        self._last_seq = None
        self._stop = threading.Event()
        self._thread = None
        # statistics
        self.frames_done = 0
        self.frames_skipped = 0
        self._detect_ms = deque(maxlen=50)

    # ---- control (called from other threads) ------------------------------------------------------

    def start(self):
        self._thread = threading.Thread(target=self._run, name="Perception", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def set_mode(self, mode):
        """Ask for the indoor or outdoor model. Returns at once; the loop does the swap."""
        if mode not in ("indoor", "outdoor"):
            return False
        with self._lock:
            self._pending_mode = mode
        return True

    def set_floor(self, msg):
        """Callback for reflex floor events {"type": "floor", "state": "ok|drop|obstacle|unknown"}.

        sw-reflex already beeps for drops and obstacles itself, so we only log the state and mention it
        in "what is in front of me".
        """
        state = msg.get("state", "unknown") if isinstance(msg, dict) else "unknown"
        if state != self.floor_state:
            print(f"[FLOOR] {self.floor_state} -> {state}")
        self.floor_state = state

    def set_range(self, msg):
        """Callback for reflex range events {"type": "range", "sensor": "sonar", "mm": 958 | null}.

        Only the front HC-SR04 is kept: the hazard scorer uses it as the real distance of objects
        straight ahead (front_m). The side ToFs look sideways at head height, not where the camera looks.
        """
        if not isinstance(msg, dict) or msg.get("sensor") != "sonar":
            return
        mm = msg.get("mm")
        self._front = ((mm / 1000.0) if isinstance(mm, (int, float)) and mm > 0 else None, time.monotonic())

    def front_m(self):
        """Latest front ultrasonic distance in metres, or None (no echo, or older than the max age)."""
        m, t = self._front
        return m if time.monotonic() - t <= config.FRONT_SENSOR_MAX_AGE_S else None

    # ---- the loop ----------------------------------------------------------------------------------

    def _run(self):
        print("[PERCEPTION] Thread started")
        last_stats = time.monotonic()
        from modules.alerts.speech_gate import GATE
        last_step = 0.0
        while not self._stop.is_set():
            # Whisper / Piper / LLM working: detection slows to one frame per
            # PAUSED_DETECTION_INTERVAL_S (CPU for them, but the world model stays fresh).
            if (config.PAUSE_DETECTION_FOR_SPEECH and GATE.is_busy()
                    and time.monotonic() - last_step < config.PAUSED_DETECTION_INTERVAL_S):
                time.sleep(0.02)
                continue
            last_step = time.monotonic()
            try:
                did_work = self.step()
            except Exception as e:              # a bad frame must never kill the safety thread
                print(f"[PERCEPTION ERROR] {type(e).__name__}: {e}")
                did_work = False
                time.sleep(0.2)
            if not did_work:
                time.sleep(0.005)               # no new frame yet: wait a little, don't spin the CPU
            if time.monotonic() - last_stats > 10:
                self._print_stats(time.monotonic() - last_stats)
                last_stats = time.monotonic()
        print("[PERCEPTION] Thread stopped")

    def _apply_pending_mode(self):
        with self._lock:
            wanted = self._pending_mode
        if wanted == self.mode:
            return
        try:
            model = self.model_loader(wanted)
        except Exception as e:
            print(f"[PERCEPTION ERROR] Could not load the {wanted} model: {e}")
            with self._lock:
                self._pending_mode = self.mode  # keep the old model (or none) instead of retrying forever
            return
        self.detector = Detector(model)
        self.mode = wanted
        # The two models know different classes, so old tracks are meaningless now: start fresh.
        self.tracker = self.tracker_factory()
        if self.scorer is not None:
            self.scorer = HazardScorer(self.scorer.geo, score_fn=self.score_fn, front_m_fn=self.front_m)
        print(f"[PERCEPTION] {wanted} model active")

    def step(self):
        """Process the newest frame if it is new. Returns True if a frame was processed."""
        self._apply_pending_mode()
        if self.detector is None:
            return False                        # no model loaded (load failed)
        slot = self.source.latest()
        if slot is None:
            return False
        frame, t, seq = slot
        if seq == self._last_seq:
            return False                        # same frame as last time
        if self._last_seq is not None and seq > self._last_seq + 1:
            self.frames_skipped += seq - self._last_seq - 1   # frames overwritten while we worked
        self._last_seq = seq

        if self.scorer is None:
            h, w = frame.shape[:2]
            geo = Geometry(w, h, cam_height_m=self.cam_height_m, tilt_deg=self.tilt_deg)
            self.scorer = HazardScorer(geo, score_fn=self.score_fn, front_m_fn=self.front_m)

        t0 = time.perf_counter()
        with self._detect_lock:                 # the assistant thread may run a fresh detection too
            detections = keep(self.detector.detect(frame), frame.shape[0])
        self._detect_ms.append(1000 * (time.perf_counter() - t0))
        tracks = self.tracker.update(detections, t)
        events = self.scorer.update(tracks, t)

        self._update_snapshot(tracks, frame)
        if self.on_frame is not None:
            self.on_frame(frame, t)
        for e in events:
            self._announce(e)
        self.frames_done += 1
        return True

    def _announce(self, e):
        role = classes.info(e.cls).role
        # "safety off" (sensors off): no distances in speech, so never "close" either.
        pid = phrases.hazard_id(e.cls, e.side, e.distance_m if self.speak_distances else None)
        d = f"{e.distance_m:.1f} m" if e.distance_m is not None else "? m"
        print(f"[HAZARD] t={e.t:7.2f}s {e.cls} {e.side} {d} closing {e.closing_mps:+.1f} m/s "
              f"score {e.score:.2f} -> {pid}")
        self.events.append((e, pid))
        # Hazards are priority 1; info classes (zebra crossing, traffic light) and everyday objects 2.
        priority = 1 if role == classes.HAZARD else 2
        ttl = config.GENERAL_TTL_MS if role == classes.GENERAL else config.HAZARD_TTL_MS
        self.sink.say(pid, priority=priority, ttl_ms=ttl)

    def _update_snapshot(self, tracks, frame):
        geo = self.scorer.geo
        snap = []
        for tr in tracks:
            ci = classes.info(tr.cls)
            snap.append({"id": tr.id, "cls": ci.name, "role": ci.role,
                         "side": geo.side(tr.box), "distance_m": geo.distance(tr.box, ci),
                         "box": tr.box})
        now = time.monotonic()
        with self._lock:
            self._snapshot = snap
            self._snapshot_time = now
            self.last_frame = frame
            for item in snap:
                self._recent[item["id"]] = (item, now)
            for k in [k for k, (_, ts) in self._recent.items() if now - ts > config.DESCRIBE_MEMORY_S]:
                del self._recent[k]

    def _print_stats(self, seconds):
        ms = sum(self._detect_ms) / len(self._detect_ms) if self._detect_ms else 0.0
        print(f"[PERCEPTION] {self.frames_done} frames processed, {self.frames_skipped} stale frames "
              f"skipped, detect {ms:.0f} ms avg, mode {self.mode}")

    # ---- world model queries ------------------------------------------------------------------------

    def snapshot(self):
        """(list of current confirmed tracks, age of that list in seconds or None)."""
        with self._lock:
            age = None if self._snapshot_time is None else time.monotonic() - self._snapshot_time
            return list(self._snapshot), age

    def _fresh(self):
        """ONE detection on the newest frame, for a question (no tracking, no confirmation wait)."""
        if self.detector is None or self.scorer is None or self.source is None:
            return []
        slot = self.source.latest()
        if slot is None:
            return []
        frame = slot[0]
        geo = self.scorer.geo
        with self._detect_lock:
            dets = keep(self.detector.detect(frame), frame.shape[0])
        out = []
        for d in dets:
            ci = classes.info(d.cls)
            out.append({"id": None, "cls": ci.name, "role": ci.role, "side": geo.side(d.box),
                        "distance_m": geo.distance(d.box, ci), "box": d.box})
        return out

    def recent(self, fresh=True):
        """What is in front now: one fresh detection + everything seen in the last DESCRIBE_MEMORY_S.

        One entry per (class, side), the biggest (nearest) box kept. Ranked by what is most in front: box centre nearest
        the image centre (in thirds), then bigger boxes, then nearer. None = the camera is not working.
        """
        tracks, age = self.snapshot()
        if age is None or age > 10.0:
            return None
        now = time.monotonic()
        with self._lock:
            items = [it for it, ts in self._recent.values() if now - ts <= config.DESCRIBE_MEMORY_S]
        if fresh:
            try:
                items = self._fresh() + items
            except Exception as e:                  # a failed extra detection must not lose the answer
                print(f"[PERCEPTION] fresh detection failed: {type(e).__name__}: {e}")
        def area(it):
            x1, y1, x2, y2 = it["box"]
            return (x2 - x1) * (y2 - y1)

        merged = {}
        for it in items:          # the same laptop tracked twice is said once
            key = (it["cls"], it["side"])
            old = merged.get(key)
            # Keep the bigger box: it is the nearer one, and the closest objects are cut by the bottom
            # edge and have NO distance, so "known distance wins" used to drop them (review 2026-12-10).
            if old is None or area(it) > area(old):
                merged[key] = it
        geo = self.scorer.geo if self.scorer is not None else None

        def rank(s):
            x1, y1, x2, y2 = s["box"]
            if geo is None:
                return (0, 0.0, s["distance_m"] if s["distance_m"] is not None else 99.0)
            off = abs((x1 + x2) / 2 - geo.W / 2) / (geo.W / 2)          # 0 = centre, 1 = edge
            area = (x2 - x1) * (y2 - y1) / (geo.W * geo.H)
            return (min(int(off * 3), 2), -round(area, 2),
                    s["distance_m"] if s["distance_m"] is not None else 99.0)
        return sorted(merged.values(), key=rank)

    def _say_item(self, s):
        where = {"left": "on your left", "ahead": "ahead", "right": "on your right"}[s["side"]]
        dist = _say_distance(s["distance_m"]) if self.speak_distances else None
        name = phrases.spoken_name(s["cls"])
        return f"{name} {where}, {dist}." if dist else f"{name} {where}."

    def describe(self, max_items=4):
        """Answer "what is in front of me?" from the world model (no new detection).

        2026-12-10: answers from everything seen in the last DESCRIBE_MEMORY_S (5 s), not only the newest
        frame: 13 of 24 answers were "Nothing detected" because tracks were being re-confirmed after the
        Whisper pause. Same class on the same side is said once.
        """
        items = self.recent()
        if items is None:
            return "The camera is not giving pictures right now."
        parts = [self._say_item(s) for s in items[:max_items]]
        if self.floor_state == "drop":
            parts.append(phrases.text("floor_drop"))
        elif self.floor_state == "obstacle":
            parts.append(phrases.text("floor_obstacle"))
        if not parts:
            return self._nothing_seen()
        return " ".join(parts)

    def _nothing_seen(self):
        """No object recognised: say what the front ultrasonic measures instead of a bare "nothing".

        The model can't tell what kind of place this is, but the ultrasonic can tell whether the way
        ahead is open (no echo within ~3 m) or something unrecognised is in front (a wall, a door frame).
        Without a range sensor (no reading ever) the old sentence is kept."""
        m, t = self._front
        if t < 0:
            return phrases.text("sys_nothing_ahead")
        m = self.front_m()
        start = "I don't see any objects in front."
        if m is None or m >= NOTHING_CLEAR_M:
            tail = "The way ahead is clear for about 3 metres." if self.speak_distances \
                else "The way ahead looks clear."
        else:
            tail = f"Something is {_say_distance(m)} ahead, maybe a wall." if self.speak_distances \
                else "Something is ahead, maybe a wall."
        return f"{start} {tail}"

    def find(self, cls):
        """Answer "is there a <cls>?" from the last DESCRIBE_MEMORY_S."""
        items = self.recent()
        if items is None:
            return "The camera is not giving pictures right now."
        hits = [s for s in items if s["cls"] == cls]
        name = phrases.spoken_name(cls)
        if not hits:
            return f"No {name.lower() if name != 'TV' else name} in view."
        return "Yes. " + " ".join(self._say_item(s) for s in hits[:2])
