"""Standby mode, the command catalog / grammar, and Vosk result parsing (2026-12-09)."""
import re

import pytest

from core import commands
from core.assistant import STANDBY_REPLY, WAKE_REPLY, Assistant
from modules.alerts.speech_gate import SpeechGate


class Router:
    def can_handle(self, c):
        return c in ("outdoor", "scan")

    def route(self, c):
        return f"did {c}"


def make():
    t = [100.0]
    gate = SpeechGate(clock=lambda: t[0])
    return t, Assistant(Router(), gate=gate)


# ---- standby -------------------------------------------------------------------------------------

def test_standby_ignores_everything_until_wake():
    _, a = make()
    assert a.handle("voice", "standby") == STANDBY_REPLY
    assert a.handle("voice", "scan") is None                 # a real command, ignored
    assert a.handle("voice", "hello") is None
    assert a.handle("voice", "what is the weather today") is None    # no "say that again" either
    assert a.handle("voice", "sight wise wake up") == WAKE_REPLY
    assert a.handle("voice", "scan") == "did scan"


def test_wake_phrase_said_right_after_the_standby_reply_is_treated_as_echo():
    # The standby reply itself contains "sight wise wake up": the speaker must not wake us up.
    t, a = make()
    a.gate.note(STANDBY_REPLY, 2.0)
    a.standby = True
    assert a.handle("voice", "sight wise wake up") is None
    t[0] += 10.0                                              # the user says it later: works
    assert a.handle("voice", "sight wise wake up") == WAKE_REPLY


def test_typed_commands_work_in_standby():
    _, a = make()
    a.handle("voice", "stand by")
    assert a.standby
    assert a.handle("typed", "scan") == "did scan"


def test_misheard_wake_phrase_starting_with_sight_wise_still_wakes():
    _, a = make()
    a.handle("voice", "standby")
    assert a.handle("voice", "sight wise review") == WAKE_REPLY      # seen in the 2026-12-10 test
    assert not a.standby


def test_sight_wise_standby_keeps_it_asleep():
    _, a = make()
    a.handle("voice", "standby")
    assert a.handle("voice", "sight wise standby") is None
    assert a.standby


def test_plain_wake_up_does_not_wake():
    _, a = make()
    a.handle("voice", "standby")
    assert a.handle("voice", "wake up") is None                # needs "sight wise"


# ---- catalog / grammar ---------------------------------------------------------------------------

def test_grammar_is_clean_and_complete():
    g = commands.grammar()
    assert g[-1] == "[unk]"
    phrases = g[:-1]
    assert len(phrases) == len(set(phrases))
    for p in phrases:
        assert re.fullmatch(r"[a-z0-9 ]+", p), p                # lowercase words, no punctuation
    for must in ["standby", "sight wise wake up", "outdoor", "indoor", "scan", "read text",
                 "identify currency", "take me to the hospital", "stop navigation", "goodbye",
                 "what is the time", "repeat that"]:
        assert must in phrases, must


def test_every_router_phrase_is_in_the_grammar():
    from core import command_router as r
    g = set(commands.grammar())
    for lst in (r.OUTDOOR_PHRASES, r.INDOOR_PHRASES, r.SCAN_PHRASES, r.OCR_PHRASES, r.CURRENCY_PHRASES,
                r.NAV_CONTROL_PHRASES):
        for p in lst:
            assert p.replace("'", "") in g or p.replace("i'm", "i am") in g, p


def test_command_list_file_renders():
    import importlib.util
    import pathlib
    spec = importlib.util.spec_from_file_location(
        "list_commands", pathlib.Path(__file__).resolve().parents[2] / "tools" / "list_commands.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    text = mod.render()
    assert "STANDBY" in text and '"sight wise wake up"' in text and '"read text"' in text


# ---- Vosk result parsing -------------------------------------------------------------------------

vosk = pytest.importorskip("vosk")


def test_parse_result_drops_unk_and_low_confidence():
    from hardware.microphone import parse_result
    w = lambda word, conf: {"word": word, "conf": conf}
    assert parse_result({"text": "[unk]", "result": [w("[unk]", 1.0)]}, 0.6)[0] is None
    assert parse_result({"text": "scan", "result": [w("scan", 0.95)]}, 0.6)[0] == "scan"
    text, conf, reason = parse_result({"text": "scan", "result": [w("scan", 0.41)]}, 0.6)
    assert text is None and reason == "low confidence"
    assert parse_result({"text": "read [unk] text",
                         "result": [w("read", 0.9), w("[unk]", 1.0), w("text", 0.9)]}, 0.6)[0] == "read text"
    assert parse_result({"text": ""}, 0.6)[0] is None


def test_parse_result_requires_an_exact_phrase_in_grammar_mode():
    from hardware.microphone import parse_result
    w = lambda word: {"word": word, "conf": 0.95}
    phrases = set(commands.grammar()[:-1])
    salad = {"text": "thank you today", "result": [w("thank"), w("you"), w("today")]}
    assert parse_result(salad, 0.6, phrases)[:3:2] == (None, "not a command")
    ok = {"text": "thank you", "result": [w("thank"), w("you")]}
    assert parse_result(ok, 0.6, phrases)[0] == "thank you"


def test_safety_off_and_on_call_the_reflex():
    calls = []
    a = Assistant(Router(), gate=SpeechGate(clock=lambda: 0.0), safety_fn=lambda on: calls.append(on) or True)
    from core.assistant import SAFETY_OFF_REPLY, SAFETY_ON_REPLY
    assert a.handle("voice", "safety off") == SAFETY_OFF_REPLY
    assert a.handle("voice", "Safety on.") == SAFETY_ON_REPLY
    assert commands.match("safety of") == "safety off"          # a typical Whisper slip
    assert calls == [False, True]


def test_safety_without_reflex_says_it_failed():
    from core.assistant import SAFETY_FAIL_REPLY
    a = Assistant(Router(), gate=SpeechGate(clock=lambda: 0.0), safety_fn=None)
    assert a.handle("voice", "safety off") == SAFETY_FAIL_REPLY
