"""faster-whisper listener (pure parts), command matching, and the LLM client (2026-12-09)."""
import io
import json

import numpy as np

from core import commands
from core.assistant import REPEAT_REPLY, Assistant
from core.llm import BLOCKED_REPLY, LocalLLM, tidy
from hardware.whisper_mic import EnergyVAD, WhisperMicrophone, accept, clean
from modules.alerts.speech_gate import SpeechGate

FRAME = 480


def tone(amp, frames):
    """`frames` 30 ms frames of a 200 Hz tone at amplitude amp (int16)."""
    t = np.arange(FRAME * frames) / 16000
    return (amp * np.sin(2 * np.pi * 200 * t)).astype(np.int16)


def noise(amp, frames, seed=0):
    return (np.random.default_rng(seed).normal(0, amp, FRAME * frames)).astype(np.int16)


def feed_all(vad, signal):
    out = []
    for k in range(0, len(signal), FRAME):
        u = vad.feed(signal[k:k + FRAME])
        if u is not None:
            out.append(u)
    return out


# ---- voice-activity detector --------------------------------------------------------------------

def test_vad_cuts_one_sentence_out_of_steady_background_noise():
    vad = EnergyVAD()
    sig = np.concatenate([noise(100, 60), noise(100, 40, 1) + tone(2000, 40), noise(100, 40, 2)])
    utts = feed_all(vad, sig)
    assert len(utts) == 1
    secs = len(utts[0]) / 16000
    assert 1.2 <= secs <= 2.4               # 1.2 s of speech + preroll + the 0.6 s ending silence


def test_vad_ignores_steady_fan_noise_and_short_clicks():
    vad = EnergyVAD()
    assert feed_all(vad, noise(800, 300)) == []                      # loud but steady: floor follows it
    click = np.concatenate([noise(100, 50), tone(5000, 4), noise(100, 50, 3)])
    assert feed_all(EnergyVAD(), click) == []                       # 120 ms: too short for a sentence


def test_vad_stops_long_utterances_at_max_length():
    vad = EnergyVAD(max_ms=3000)
    utts = feed_all(vad, np.concatenate([noise(100, 30), tone(3000, 200)]))
    assert utts and len(utts[0]) / 16000 <= 3.1


# ---- whisper result filter ----------------------------------------------------------------------

def seg(nsp=0.1, lp=-0.3):
    return {"no_speech_prob": nsp, "avg_logprob": lp}


def test_clean_and_accept():
    assert clean(" Sight-Wise, wake up!") == "sight wise wake up"
    assert accept([seg()], " What's in front of me?") == ("whats in front of me", "ok")
    assert accept([seg()], " Thank you.")[0] is None                # classic hallucination on silence
    assert accept([seg(nsp=0.9)], " Read text.")[1] == "no speech"
    assert accept([seg(lp=-1.6)], " Read text.")[1] == "low confidence"
    assert accept([], "")[1] == "empty"


# ---- command matching ---------------------------------------------------------------------------

def test_match_maps_whisper_sentences_to_commands():
    assert commands.match("What's in front of me?") == "what is in front of me"
    assert commands.match("Read the text.") == "read the text"
    assert commands.match("Identify the currency") == "identify the currency"
    assert commands.match("indor mode") == "indoor mode"                # small slip
    assert commands.match("Sight wise, wake up.") == "sight wise wake up"
    assert commands.match("What is the capital of France?") == "what is the capital of france"


# ---- listener end to end (fake transcriber, no microphone) --------------------------------------

class FakeTranscriber:
    model_dir = "fake"

    def __init__(self, text, segs=None):
        self.text, self.segs = text, segs if segs is not None else [seg()]

    def transcribe(self, pcm):
        return self.text, self.segs


def test_listener_puts_matched_command_in_queue():
    mic = WhisperMicrophone(transcriber=FakeTranscriber(" What's in front of me?"), debug=False)
    assert mic.handle_utterance(tone(2000, 40)) == "what is in front of me"
    assert mic.get_command(timeout=0.1) == "what is in front of me"


def test_listener_drops_hallucination():
    mic = WhisperMicrophone(transcriber=FakeTranscriber(" Thank you."), debug=False)
    assert mic.handle_utterance(tone(2000, 40)) is None
    assert mic.get_command(timeout=0.05) is None


# ---- LLM client ---------------------------------------------------------------------------------

class FakeHTTP:
    def __init__(self, content=None, fail=False):
        self.content, self.fail, self.requests = content, fail, []

    def __call__(self, req, timeout):
        import urllib.error
        if self.fail:
            raise urllib.error.URLError("connection refused")
        self.requests.append(req)
        body = json.dumps({"choices": [{"message": {"content": self.content}}]}).encode()
        r = io.BytesIO(body)
        r.status = 200
        r.__enter__ = lambda s=r: s
        r.__exit__ = lambda *a: None
        return _Ctx(r)


class _Ctx:
    def __init__(self, r):
        self.r = r

    def __enter__(self):
        return self.r

    def __exit__(self, *a):
        return False


def test_tidy_strips_markdown_emoji_and_long_answers():
    assert tidy("**Paris** is the capital. It is in France. It has the Eiffel Tower. 😀") == \
        "Paris is the capital. It is in France."


def test_llm_reply_and_history():
    http = FakeHTTP("Paris is the capital of France.")
    llm = LocalLLM(url="http://x", opener=http)
    assert llm.reply("what is the capital of france") == "Paris is the capital of France."
    sent = json.loads(http.requests[0].data)
    assert sent["messages"][0]["role"] == "system" and sent["max_tokens"] > 0
    assert len(llm.history) == 2


def test_llm_never_answers_medicine_or_safety_questions():
    http = FakeHTTP("Take two tablets.")
    llm = LocalLLM(url="http://x", opener=http)
    assert llm.reply("how many tablets of panadol should i take") == BLOCKED_REPLY
    assert llm.reply("is it safe to cross the road") == BLOCKED_REPLY
    assert http.requests == []                                       # never even asked the model


def test_llm_down_returns_none():
    assert LocalLLM(url="http://x", opener=FakeHTTP(fail=True)).reply("tell me about mars") is None


# ---- assistant + LLM ----------------------------------------------------------------------------

class Router:
    def can_handle(self, c):
        return False


def assistant(llm):
    return Assistant(Router(), gate=SpeechGate(clock=lambda: 0.0), llm=llm)


def test_assistant_sends_unknown_speech_to_llm():
    a = assistant(LocalLLM(url="http://x", opener=FakeHTTP("Mars is the fourth planet.")))
    assert a.handle("voice", "tell me about mars") == "Mars is the fourth planet."


def test_assistant_falls_back_to_repeat_when_llm_down():
    a = assistant(LocalLLM(url="http://x", opener=FakeHTTP(fail=True)))
    assert a.handle("voice", "tell me about mars") == REPEAT_REPLY


def test_standby_also_silences_the_llm():
    http = FakeHTTP("Mars is red.")
    a = assistant(LocalLLM(url="http://x", opener=http))
    a.handle("voice", "standby")
    assert a.handle("voice", "tell me about mars") is None
    assert http.requests == []


def test_partial_commands_map_to_the_full_command():
    assert commands.match("front of me") == "what is in front of me"
    assert commands.match("anything in front of me") == "what is in front of me"
    assert commands.match("i have got a bottle") == "i have got a bottle"


def test_only_real_questions_go_to_the_llm():
    http = FakeHTTP("Paris.")
    a = assistant(LocalLLM(url="http://x", opener=http))
    assert a.handle("voice", "book it out i believe") is None              # not a question: silent
    assert http.requests == []
    assert a.handle("voice", "what is the capital of france") == "Paris."
    assert commands.is_question("tell me about pakistan") and not commands.is_question("i have got a bottle")


def test_llm_streams_sentence_by_sentence():
    # llama-server stream: tokens arrive in pieces; each sentence is handed over as soon as it ends,
    # and reading stops after two sentences (the third is never spoken).
    tokens = ["Allama", " Iqbal was", " a poet.", " He wrote", " in Urdu", " and Persian. ", "He also", " studied law."]
    lines = [b": ping\n"] + [b"data: " + json.dumps({"choices": [{"delta": {"content": tk}}]}).encode() + b"\n"
                             for tk in tokens] + [b"data: [DONE]\n"]

    def opener(req, timeout=None):
        r = io.BytesIO(b"".join(lines))
        r.status = 200
        opener.sent = json.loads(req.data)
        return _Ctx(r)
    got = []
    llm = LocalLLM(url="http://x", opener=opener)
    answer = llm.reply("sight wise who is allama iqbal", on_sentence=got.append)
    assert opener.sent["stream"] is True
    assert got == ["Allama Iqbal was a poet.", "He wrote in Urdu and Persian."]
    assert answer == "Allama Iqbal was a poet. He wrote in Urdu and Persian."
    assert llm.history[-1]["content"] == answer


def test_assistant_speaks_streamed_llm_answer_itself():
    from core.assistant import Assistant
    from modules.alerts.speech_gate import SpeechGate

    class R:
        perception = None

        def can_handle(self, c):
            return False

    class L:
        def reply(self, q, on_sentence=None):
            for s in ("One.", "Two."):
                on_sentence(s)
            return "One. Two."
    spoken = []
    a = Assistant(R(), gate=SpeechGate(clock=lambda: 0.0), llm=L(), speak_fn=spoken.append)
    assert a.handle("voice", "what is the tallest mountain in the world") is None   # already spoken
    assert spoken == ["One.", "Two."]


def test_moonshine_first_whisper_only_when_not_actionable():
    import numpy as np
    from hardware.whisper_mic import WhisperMicrophone

    class T:
        def __init__(self, text, lp=-0.2):
            self.text, self.calls, self.lp = text, 0, lp

        def transcribe(self, pcm):
            self.calls += 1
            return self.text, [{"no_speech_prob": 0.0, "avg_logprob": self.lp}]
    pcm = np.zeros(16000, np.int16)

    def mic(first, second):
        m = WhisperMicrophone(debug=False, transcriber=T(first))
        m.fallback, m.engine, m.min_logprob = T(second), "moonshine", -1.0
        return m
    m = mic("What's in front of me?", "unused")                 # a command: Moonshine's text, no Whisper
    assert m.handle_utterance(pcm) == "what is in front of me" and m.fallback.calls == 0
    m = mic("beep song", "Beeps on.")                           # misheard: Whisper decides
    assert m.handle_utterance(pcm) == "beeps on" and m.fallback.calls == 1
    m = mic("who was elama ikval", "Who was Allama Iqbal?")     # AI question: Whisper's better text
    assert m.handle_utterance(pcm) == "who was allama iqbal" and m.fallback.calls == 1
    m = mic("is there a chair", "unused")                       # object question is actionable
    assert m.handle_utterance(pcm) == "is there a chair" and m.fallback.calls == 0
    m = WhisperMicrophone(debug=False, transcriber=T("What is the capital of Turkey?", lp=-0.03))
    m.fallback, m.engine, m.min_logprob = T("unused"), "moonshine", -1.0
    assert m.handle_utterance(pcm) == "what is the capital of turkey" and m.fallback.calls == 0   # sure


def test_product_name_spellings():
    from hardware.whisper_mic import clean
    for s in ("Sitewise standby", "Cite wise, standby", "SightWise standby", "Side-wise standby"):
        assert clean(s) == "sight wise standby"
    assert clean("the site wise people") == "the site wise people"       # only at the start
