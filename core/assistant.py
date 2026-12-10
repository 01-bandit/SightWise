"""Command loop logic: decides how SightWise answers one command (voice or typed).

Moved out of main.py so it can be unit-tested without a camera, microphone or speaker.

Order of checks for one command:
  1. a farewell ("goodbye") ends the conversation ONLY (D17): it is answered, and nothing else
     happens. The perception thread, the reflex and the safety monitor keep running, because
     background speech ("ok, bye!") must never be able to switch the safety layer off;
  2. router commands (mode, navigation, currency, read, scan). Navigation no longer blocks the
     others (D4): the old "ignore everything while navigating" rule is gone;
  3. small talk (core/conversation.py);
  4. otherwise "please say that again" (voice) or the command list (typed).

Speaker setup (D52, 2026-12-09): the microphone can hear SightWise's own voice. Before any of the
checks above, a voice command made only of words SightWise just said is dropped as an echo
(modules/alerts/speech_gate.py). And "please say that again" is said at most once in a row: after
that, speech it can't understand is ignored silently until a command works, so a misheard echo or
background talk can't start an endless "please say that again" loop. One-word noise ("a", "and")
never gets the reply at all.

Standby (2026-12-09): "standby" makes the assistant ignore every voice command silently until
"sight wise wake up". For presentations, so talking to an audience never triggers replies. Only
the voice side sleeps: obstacle beeps and hazard warnings come from other threads and keep going.
Typed commands still work in standby (they can't be accidental).

General conversation (2026-12-09): voice input of two or more words that is neither a command nor
small talk goes to the local LLM (core/llm.py) when it is running. If it is down or too slow, the
"please say that again" rule above applies.
"""

from core import commands
from core import objects
from core.conversation import find_response, is_farewell, normalize, remember_reply, GOODBYE_REPLY
from modules.alerts.speech_gate import GATE
from modules.speech import phrases

REPEAT_REPLY = phrases.text("sys_repeat")
STANDBY_REPLY = "Standby. Say sight wise wake up to continue."
SAFETY_OFF_REPLY = "Safety sensors off. Say safety on to turn them back on."
SAFETY_ON_REPLY = "Safety sensors on."
SAFETY_FAIL_REPLY = "I could not change the safety sensors."
WAKE_REPLY = "I am back. How can I help?"

UNKNOWN_COMMAND_REPLY = (
    "I do not understand that command. "
    "Please say outside, inside, scan, "
    "read text, or identify currency."
)


class Assistant:
    def __init__(self, router, gate=GATE, llm=None, safety_fn=None, speak_fn=None):
        self.router = router
        self.gate = gate
        # speak_fn(sentence): speaks one sentence and waits for it. If given, LLM answers are streamed
        # sentence by sentence through it and handle() returns None for them (already spoken).
        self.speak_fn = speak_fn
        self.llm = llm                      # core.llm.LocalLLM or None: answers general conversation
        self.safety_fn = safety_fn          # safety_fn(on: bool) -> bool: range-sensor beeps on/off
        self.conversation_active = True     # False after "goodbye"; any new command reopens it
        self.asked_to_repeat = False        # True after "please say that again", until a command works
        self.standby = False                # True after "standby", until a wake phrase

    def handle(self, source, command):
        """Return the reply text for one command, or None for nothing to say."""
        command = normalize(command)
        if not command:
            return None

        # Our own voice coming back through the mic (checked first: an echoed "Goodbye." must not
        # count as a farewell, an echoed "say that again" must not count as the repeat command).
        if source == "voice" and self.gate.is_echo(command):
            print(f"[VOICE] Ignored (echo of our own speech): {command}")
            return None

        if self.standby:
            # Wake on the exact phrase, or on "sight wise" + one or two words (except standby itself):
            # Whisper heard "sight wise wake up" as "sight wise review" in the 2026-12-10 test and the
            # glasses stayed asleep.
            # At most 2 words after "sight wise" (review 2026-12-10): "Sight Wise is built by three
            # students" in the presentation must not wake it.
            if commands.is_wake(command) or (command.startswith("sight wise")
                                             and len(command.split()) <= 4
                                             and not commands.is_standby(command)):
                self.standby = False
                self.asked_to_repeat = False
                print("[SYSTEM] Awake: voice commands on.")
                remember_reply(WAKE_REPLY)
                return WAKE_REPLY
            if source == "voice":
                print(f"[VOICE] Ignored (standby): {command}")
                return None
        elif commands.is_standby(command):
            self.standby = True
            print("[SYSTEM] Standby: voice commands off until 'sight wise wake up'. Safety keeps running.")
            return STANDBY_REPLY

        if commands.is_wake(command):       # "wake up" while already awake: just confirm
            return WAKE_REPLY

        # "sight wise <something>" is a deliberate address (2026-12-10): commands are matched on what
        # follows ("sight wise what is in front of me" -> scan); anything else of 3+ words in total
        # goes to the LLM ("sight wise who is Allama Iqbal"), even without a question word.
        addressed = False
        if command.startswith("sight wise "):
            rest = command[len("sight wise "):].strip()
            if rest:
                addressed = len(command.split()) >= 3
                command = commands.match(rest)
                if commands.is_wake(command):
                    return WAKE_REPLY

        if commands.is_safety_off(command) or commands.is_safety_on(command):
            on = commands.is_safety_on(command)
            ok = self.safety_fn is not None and bool(self.safety_fn(on))
            print(f"[SYSTEM] Safety sensors {'on' if on else 'off'}" + ("" if ok else " FAILED"))
            self.asked_to_repeat = False
            return (SAFETY_ON_REPLY if on else SAFETY_OFF_REPLY) if ok else SAFETY_FAIL_REPLY

        if is_farewell(command):
            self.conversation_active = False
            print("[SYSTEM] Conversation ended. Hazard alerts and safety keep running.")
            remember_reply(GOODBYE_REPLY)
            return GOODBYE_REPLY

        self.conversation_active = True

        if self.router.can_handle(command):
            self.asked_to_repeat = False
            reply = self.router.route(command)
            remember_reply(reply)
            return reply

        perception = getattr(self.router, "perception", None)
        wanted = objects.parse_query(command)
        if wanted is not None and perception is not None:
            # "is there a bottle", "any door", "where is my phone": one class, yes or no.
            self.asked_to_repeat = False
            print(f"\n[COMMAND] find {wanted}")
            reply = perception.find(wanted)
            remember_reply(reply)
            return reply

        reply = find_response(command)
        if reply:
            self.asked_to_repeat = False
            print(f"\n[COMMAND] {command}")
            remember_reply(reply)
            return reply

        if source == "typed":
            return UNKNOWN_COMMAND_REPLY

        if len(command.split()) < 2 and not addressed:
            print(f"\n[VOICE] Ignored (one word, not a command): {command}")
            return None
        asked_llm = self.llm is not None and (commands.is_question(command) or addressed)
        if asked_llm:
            # Not a command and not small talk: a question for the local LLM (core/llm.py).
            print(f"\n[LLM] Question: {command}")
            reply = self.llm.reply(command, on_sentence=self.speak_fn) if self.speak_fn \
                else self.llm.reply(command)
            if reply:
                self.asked_to_repeat = False
                print(f"[LLM] Answer: {reply}")
                remember_reply(reply)
                return None if self.speak_fn else reply
        if not asked_llm and not addressed and not commands.is_near_command(command):
            # Talk to other people / background: not close to any command, so no reply at all.
            print(f"\n[VOICE] Ignored (not close to any command): {command}")
            return None
        if self.asked_to_repeat:
            print(f"\n[VOICE] Not understood, already asked once: {command}")
            return None
        print(f"\n[VOICE] Not understood: {command}")
        self.asked_to_repeat = True
        return REPEAT_REPLY


def common_replies():
    """Fixed replies worth having in the TTS cache before they are first needed."""
    from core import conversation
    texts = [REPEAT_REPLY, STANDBY_REPLY, WAKE_REPLY, SAFETY_OFF_REPLY, SAFETY_ON_REPLY,
             UNKNOWN_COMMAND_REPLY]
    texts += [r for _, r in conversation.PATTERNS if isinstance(r, str)]
    texts += [r for _, r in conversation.EXACT_PATTERNS if isinstance(r, str)]
    try:
        from core.llm import BLOCKED_REPLY
        texts.append(BLOCKED_REPLY)
    except ImportError:
        pass
    return texts
