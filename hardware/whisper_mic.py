"""Microphone input with faster-whisper (2026-12-09): SPH0645 I2S mic -> voice-activity cut -> Whisper.

Replaces Vosk (hardware/microphone.py, kept as the fallback: config.STT_ENGINE = "vosk"). Vosk's
small model and even its grammar mode were too inaccurate with the glasses' microphone. Whisper is
much better at real speech but is not a streaming recogniser: it transcribes a finished piece of
audio. So the pipeline is

  arecord (16 kHz, left channel of the I2S mic)
    -> capture thread: 30 ms frames -> EnergyVAD finds where a sentence starts and ends
    -> queue of finished utterances (at most 2; older ones are dropped if Whisper falls behind)
    -> worker thread: WhisperTranscriber -> text filter -> commands.match() -> self.commands queue

The rest of SightWise sees the same interface as the Vosk Microphone: start(), stop(), pause(),
resume(), get_command(), the `commands` queue and deaf_fn (speech_gate: deaf while SightWise talks).

Cost on the Pi 4 (estimate until measured): tiny.en ~1-1.5 s per command after the 0.6 s of
silence that ends it; base.en ~2.5-4 s. Whisper runs on WHISPER_THREADS cores (2), so YOLO keeps
the third core of sw-main's three.
"""
import json
import os
import queue
import re
import subprocess
import threading
import time

import numpy as np

import config

SAMPLE_RATE = 16000
FRAME = 480                                   # 30 ms at 16 kHz
ALSA_DEVICE = "plughw:CARD=sph0645"

# Whisper's well-known inventions on silence or noise (it was trained on subtitles).
HALLUCINATIONS = {
    "you", "thank you", "thanks", "thank you very much", "thanks for watching", "thank you for watching",
    "bye", "okay", "oh", "uh", "um", "hmm", "so", "i", "the", "a", "and", "yeah", "please subscribe",
    "subtitles by the amaraorg community", "music", "applause", "silence",
}


def clean(text):
    """Lowercase words only: "Sight-Wise, wake up!" -> "sight wise wake up"."""
    text = text.lower().replace("-", " ")
    text = re.sub(r"[^a-z0-9' ]+", " ", text).replace("'", "")
    text = " ".join(text.split())
    # The product name as recognisers spell it (Moonshine: "sitewise", "cite wise"; Whisper: "sightwise").
    return re.sub(r"^(sightwise|sitewise|site wise|cite wise|side wise|sidewise)\b", "sight wise", text)


_ROUTER = None


def _router_handles(text):
    """CommandRouter.can_handle without building a router (its keyword checks use no state)."""
    global _ROUTER
    if _ROUTER is None:
        from core.command_router import CommandRouter
        _ROUTER = object.__new__(CommandRouter)
    try:
        return bool(_ROUTER.can_handle(text))
    except Exception:
        return False


def actionable(text):
    """True if the glasses would act on this text directly: a command phrase (after fuzzy matching),
    an object question ("is there a chair"), or a small-talk reply. Questions for the AI and
    background talk are not."""
    from core import commands, conversation, objects
    cmd = commands.match(text)
    if cmd in commands.phrase_set():
        return True
    if _router_handles(cmd):              # currency / OCR / scan / modes / navigation by keyword
        return True
    if objects.parse_query(text) is not None:
        return True
    return bool(conversation.find_response(conversation.normalize(text)))


class EnergyVAD:
    """Finds sentences in a stream of 30 ms int16 frames by loudness against a moving noise floor.

    The floor follows the background (fan, room) while nobody speaks, so a steady noise never
    counts as speech. Speech starts when `start_frames` frames in a row are `start_ratio` times
    louder than the floor (3x = +9.5 dB), and ends after `end_ms` below `end_ratio` x floor.
    feed() returns the finished utterance (int16 array, with `preroll_ms` of audio before the start
    so the first consonant is not cut), or None.
    """

    def __init__(self, start_ratio=3.0, end_ratio=2.0, start_frames=3, end_ms=600, min_ms=300,
                 max_ms=8000, preroll_ms=300, floor_alpha=0.05, min_floor=30.0):
        self.start_ratio, self.end_ratio, self.start_frames = start_ratio, end_ratio, start_frames
        self.end_frames = end_ms // 30
        self.min_frames, self.max_frames = min_ms // 30, max_ms // 30
        self.pre_frames = preroll_ms // 30
        self.floor_alpha, self.min_floor = floor_alpha, min_floor
        self.reset()

    def reset(self):
        self.floor = None
        self._pre, self._utt = [], []
        self._loud_run = 0
        self._quiet_run = 0
        self._voiced = 0                      # frames above end_ratio x floor in this utterance
        self.in_speech = False

    def feed(self, frame):
        rms = float(np.sqrt(np.mean(frame.astype(np.float64) ** 2))) if len(frame) else 0.0
        if self.floor is None:
            self.floor = max(rms, self.min_floor)
        if not self.in_speech:
            self._pre.append(frame)
            if len(self._pre) > self.pre_frames + self.start_frames:
                self._pre.pop(0)
            if rms > self.start_ratio * self.floor:
                self._loud_run += 1
                if self._loud_run >= self.start_frames:
                    self.in_speech = True
                    self._utt = list(self._pre)
                    self._quiet_run = 0
                    self._voiced = self.start_frames
            else:
                self._loud_run = 0
                # only quiet frames move the floor, so speech never raises it
                self.floor = max(self.min_floor, (1 - self.floor_alpha) * self.floor + self.floor_alpha * rms)
            return None
        self._utt.append(frame)
        loud = rms >= self.end_ratio * self.floor
        self._voiced += loud
        self._quiet_run = 0 if loud else self._quiet_run + 1
        if self._quiet_run >= self.end_frames or len(self._utt) >= self.max_frames:
            utt = self._utt
            self.in_speech, self._utt, self._pre, self._loud_run = False, [], [], 0
            if self._voiced < self.min_frames:
                return None                    # a click or a cough, not a sentence
            return np.concatenate(utt)
        return None


def accept(segments, text, min_logprob=None):
    """Recogniser output -> (cleaned text or None, reason). segments: dicts with no_speech_prob, avg_logprob."""
    t = clean(text)
    if not t:
        return None, "empty"
    if t in HALLUCINATIONS:
        return None, "typical whisper filler"
    if segments:
        if all(s["no_speech_prob"] > config.WHISPER_MAX_NO_SPEECH for s in segments):
            return None, "no speech"
        floor = config.WHISPER_MIN_LOGPROB if min_logprob is None else min_logprob
        if sum(s["avg_logprob"] for s in segments) / len(segments) < floor:
            return None, "low confidence"
    return t, "ok"


class WhisperTranscriber:
    def __init__(self, model_dir=None, threads=None, prompt=None):
        from faster_whisper import WhisperModel
        self.model_dir = str(model_dir or config.WHISPER_MODEL_DIR)
        self.model = WhisperModel(self.model_dir, device="cpu", compute_type="int8",
                                  cpu_threads=threads or config.WHISPER_THREADS)
        self.prompt = prompt

    def transcribe(self, pcm_int16):
        audio = pcm_int16.astype(np.float32) / 32768.0
        segments, _info = self.model.transcribe(
            audio, language="en", beam_size=1, condition_on_previous_text=False,
            without_timestamps=True, vad_filter=False, initial_prompt=self.prompt,
            # A command is a few words. Whisper can get stuck repeating itself on unclear audio
            # ("I'm going to go to the hospital, and I'm going to go to ..." took 22.5 s on the Pi);
            # 40 tokens (~30 words) caps that at ~2 s of decoding.
            max_new_tokens=config.WHISPER_MAX_TOKENS,
            # One decoding pass only. By default Whisper re-decodes up to 5 more times with rising
            # temperature when it is unsure; on the Pi each pass costs ~4 s, which is where the
            # 16-24 s transcriptions of background talk came from (2026-12-10). Unsure = rejected.
            temperature=0.0)
        segs = [{"text": s.text, "no_speech_prob": s.no_speech_prob, "avg_logprob": s.avg_logprob}
                for s in segments]          # the generator does the work here
        return "".join(s["text"] for s in segs), segs


class WhisperMicrophone:
    def __init__(self, debug=True, deaf_fn=None, transcriber=None):
        from core import commands
        self.debug = debug
        self.deaf_fn = deaf_fn
        self.commands = queue.Queue()
        self.is_listening = False
        self.is_paused = False
        self._utts = queue.Queue(maxsize=2)
        self._proc = None
        self._threads = []
        self._match = commands.match
        # The prompt nudges Whisper toward our vocabulary ("sight wise", "currency", ...).
        prompt = config.WHISPER_PROMPT
        self.min_logprob = config.WHISPER_MIN_LOGPROB
        engine = "faster-whisper"
        self.fallback = None                 # Whisper, re-run when Moonshine's text is not actionable
        if transcriber is None and config.STT_ENGINE == "moonshine":
            # Moonshine (hardware/moonshine_stt.py): same VAD / filter / matcher, ~4x faster on the Pi.
            from hardware.moonshine_stt import MoonshineTranscriber
            transcriber = MoonshineTranscriber()
            self.min_logprob = config.MOONSHINE_MIN_LOGPROB
            engine = "moonshine"
            if config.MOONSHINE_WHISPER_FALLBACK:
                self.fallback = WhisperTranscriber(prompt=prompt)
        self.transcriber = transcriber or WhisperTranscriber(prompt=prompt)
        self.engine = engine
        # 2026-12-10 real-mic test (76 sentences played into the glasses' mic): the old settings
        # (3 loud frames to start, 300 ms voiced minimum) dropped 10 short commands as "too short"
        # ("safety off", "beeps on", "goodbye"); 2 frames + 200 ms caught 76/76 with no false starts.
        self.vad = EnergyVAD(start_frames=config.VAD_START_FRAMES, min_ms=config.VAD_MIN_MS,
                             end_ms=config.VAD_END_MS, min_floor=config.VAD_MIN_FLOOR)
        print(f"[MIC] {engine} {os.path.basename(getattr(self.transcriber, 'model_dir', '?'))}, "
              f"{config.WHISPER_THREADS} threads")

    # ---- same interface as hardware/microphone.Microphone ------------------------------------------

    def start(self):
        if self.is_listening:
            return
        self.is_listening = True
        self.is_paused = False
        self._threads = [threading.Thread(target=self._capture, name="MicCapture", daemon=True),
                         threading.Thread(target=self._worker, name="Whisper", daemon=True)]
        for t in self._threads:
            t.start()

    def pause(self):
        self.is_paused = True

    def resume(self):
        self.is_paused = False

    def get_command(self, timeout=None):
        try:
            return self.commands.get(timeout=timeout)
        except queue.Empty:
            return None

    def stop(self):
        self.is_listening = False
        if self._proc:
            self._proc.terminate()
        try:
            self._utts.put_nowait(None)
        except queue.Full:
            pass
        for t in self._threads:
            t.join(timeout=2)

    # ---- threads ------------------------------------------------------------------------------------

    def _capture(self):
        cmd = ["arecord", "-q", "-D", ALSA_DEVICE, "-c", "2", "-r", str(SAMPLE_RATE),
               "-f", "S32_LE", "-t", "raw"]
        self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        frame_bytes = FRAME * 8                  # 2 channels x 4 bytes
        deaf_before = False
        while self.is_listening:
            raw = self._proc.stdout.read(frame_bytes)
            if len(raw) < frame_bytes:
                if self.is_listening and self.debug:
                    print("[MIC] Audio stream ended unexpectedly")
                break
            deaf = self.is_paused or (self.deaf_fn is not None and self.deaf_fn())
            if deaf:
                deaf_before = True
                continue
            if deaf_before:                      # drop any half sentence that overlapped our voice
                floor = self.vad.floor
                self.vad.reset()
                self.vad.floor = floor           # but keep the learned background level
                deaf_before = False
            left = np.frombuffer(raw, dtype=np.int32)[0::2].astype(np.float64) / 65536.0
            left -= left.mean()
            frame = np.clip(left * config.MIC_GAIN, -32768, 32767).astype(np.int16)
            utt = self.vad.feed(frame)
            if utt is not None:
                try:
                    self._utts.put_nowait(utt)
                except queue.Full:               # Whisper is behind: keep the newest sentence
                    try:
                        self._utts.get_nowait()
                    except queue.Empty:
                        pass
                    self._utts.put_nowait(utt)
        self.is_listening = False
        if self._proc:
            self._proc.terminate()

    def _worker(self):
        while True:
            utt = self._utts.get()
            if utt is None:
                break
            self.handle_utterance(utt)

    def handle_utterance(self, utt):
        """One finished utterance -> command queue.

        With Moonshine + fallback (config.STT_ENGINE = "moonshine"): Moonshine first (~1 s on the Pi).
        If its text is something the glasses act on (a command phrase, "is there a ...", small talk),
        that is used at once. Otherwise - a question for the AI, background talk, or a command
        Moonshine misheard ("beep song", "in dot mode") - Whisper re-transcribes the same audio
        (~4 s) and its text is used. Pi test 2026-12-10 (76 sentences): as accurate as Whisper alone
        (43/52 commands, 16/16 questions, no wrong command run), commands ~1 s instead of ~3.9 s."""
        t0 = time.monotonic()
        try:
            # No speech_gate busy flag here (2026-12-10 review): the recogniser runs for every sound
            # the VAD picks up, background talk included, and slowing detection to 1 frame/s meanwhile
            # meant a chair approached at walking speed was never warned about.
            if self.fallback is not None:
                # Moonshine takes ~0.4 s alone but 1-2 s while YOLO runs flat out (live test
                # 2026-12-10), so detection slows to PAUSED_DETECTION_INTERVAL_S for that short moment
                # only. The Whisper fallback (3-4 s) does NOT pause detection.
                from modules.alerts.speech_gate import GATE
                with GATE.busy():
                    text, segs = self.transcriber.transcribe(utt)
            else:
                text, segs = self.transcriber.transcribe(utt)
        except Exception as e:
            print(f"[MIC] {self.engine} failed: {type(e).__name__}: {e}")
            text, segs = "", []
        dt = time.monotonic() - t0
        heard, reason = accept(segs, text, self.min_logprob)
        stt = "whisper" if self.engine == "faster-whisper" else self.engine
        timing = f"{stt} {dt:.1f} s"
        sure = bool(segs) and segs[0].get("avg_logprob", -99) >= config.MOONSHINE_SURE_LOGPROB
        if self.fallback is not None and not (heard and (actionable(heard) or sure)):
            first = text.strip()
            t1 = time.monotonic()
            try:
                text, segs = self.fallback.transcribe(utt)
            except Exception as e:
                print(f"[MIC] whisper fallback failed: {type(e).__name__}: {e}")
                text, segs = "", []
            heard, reason = accept(segs, text, config.WHISPER_MIN_LOGPROB)
            timing = f"{stt} {dt:.1f} s ({first!r}) + whisper {time.monotonic() - t1:.1f} s"
        audio_s = len(utt) / SAMPLE_RATE
        if heard is None:
            if self.debug and reason != "empty":
                print(f"[MIC] Ignored ({reason}): {text.strip()!r} ({audio_s:.1f} s audio, {timing})")
            return None
        cmd = self._match(heard)
        if self.debug:
            shown = heard if cmd == heard else f"{heard} -> {cmd}"
            print(f"[MIC] Heard: {shown} ({audio_s:.1f} s audio, {timing})")
        self.commands.put(cmd)
        return cmd

if __name__ == "__main__":
    mic = WhisperMicrophone()
    mic.start()
    print("Listening... speak now (Ctrl+C to stop)")
    try:
        while True:
            mic.get_command(timeout=1)
    except KeyboardInterrupt:
        pass
    finally:
        mic.stop()
