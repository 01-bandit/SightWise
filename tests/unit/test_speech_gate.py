"""Speaker-setup fixes: the speech gate and the "please say that again" loop (2026-12-09)."""
from core.assistant import REPEAT_REPLY, Assistant
from modules.alerts.speech_gate import SpeechGate, words


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class Router:
    """Knows one command: 'outdoor'."""

    def can_handle(self, c):
        return c == "outdoor"

    def route(self, c):
        return "Outdoor mode."


def make(clock=None):
    clock = clock or Clock()
    gate = SpeechGate(clock=clock, tail_s=1.0, echo_window_s=6.0)
    return clock, gate, Assistant(Router(), gate=gate)


# ---- speech gate ---------------------------------------------------------------------------------

def test_words_strip_punctuation_and_case():
    assert words("Please say that again.") == ["please", "say", "that", "again"]


def test_deaf_while_playing_plus_tail():
    clock, gate, _ = make()
    assert not gate.is_deaf()
    gate.note("Outdoor mode.", 1.2)
    assert gate.is_deaf()
    clock.t += 2.1                      # 1.2 s clip + 1.0 s tail = deaf until +2.2
    assert gate.is_deaf()
    clock.t += 0.2
    assert not gate.is_deaf()


def test_queued_outputs_add_up():
    clock, gate, _ = make()
    gate.note("first", 2.0)
    gate.note("second", 2.0)            # plays after the first: quiet at +4, deaf until +5
    clock.t += 4.9
    assert gate.is_deaf()
    clock.t += 0.2
    assert not gate.is_deaf()


def test_echo_only_within_window_and_only_if_all_words_were_said():
    clock, gate, _ = make()
    gate.note("Outdoor mode.", 1.0)
    assert gate.is_echo("outdoor")
    assert gate.is_echo("outdoor mode")
    assert not gate.is_echo("indoor mode")          # "indoor" was never said
    clock.t += 1.0 + 6.1                            # ended 6.1 s ago: past the window
    assert not gate.is_echo("outdoor")


def test_beeps_make_deaf_but_never_count_as_echo():
    _, gate, _ = make()
    gate.note("", 0.4)
    assert gate.is_deaf()
    assert not gate.is_echo("a")


# ---- assistant -----------------------------------------------------------------------------------

def test_echo_of_own_announcement_is_not_a_command():
    _, gate, a = make()
    gate.note("Outdoor mode.", 1.0)
    assert a.handle("voice", "outdoor") is None     # the bug seen on the Pi
    assert a.handle("typed", "outdoor") == "Outdoor mode."   # typed commands are never echoes


def test_echoed_please_say_that_again_does_not_loop():
    clock, gate, a = make()
    gate.note(REPEAT_REPLY, 1.5)
    assert a.handle("voice", "say that again") is None


def test_repeat_reply_only_once_in_a_row():
    _, _, a = make()
    assert a.handle("voice", "sight wise weather") == REPEAT_REPLY
    assert a.handle("voice", "some background talk") is None     # silent: already asked
    assert a.handle("voice", "more talking here") is None
    assert a.handle("voice", "outdoor") == "Outdoor mode."        # a command works...
    assert a.handle("voice", "sight wise mumble") == REPEAT_REPLY  # ...so the next miss may ask again


def test_talk_that_is_not_close_to_a_command_gets_no_reply():
    _, _, a = make()
    for said in ["you are very very proud of us i am very good with that", "another channel",
                 "i want to get it look", "book it out i believe"]:
        assert a.handle("voice", said) is None
    assert not a.asked_to_repeat
    assert a.handle("voice", "safety of") is not None              # a near-command still answers


def test_one_word_noise_gets_no_reply():
    _, _, a = make()
    assert a.handle("voice", "a") is None
    assert a.handle("voice", "and") is None
    assert not a.asked_to_repeat


def test_user_can_still_speak_after_the_echo_window():
    clock, gate, a = make()
    gate.note("Outdoor mode.", 1.0)
    clock.t += 8.0
    assert a.handle("voice", "outdoor") == "Outdoor mode."
