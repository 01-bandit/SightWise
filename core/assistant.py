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
"""

from core.conversation import find_response, is_farewell, normalize, remember_reply, GOODBYE_REPLY
from modules.speech import phrases

REPEAT_REPLY = phrases.text("sys_repeat")

UNKNOWN_COMMAND_REPLY = (
    "I do not understand that command. "
    "Please say outside, inside, scan, "
    "read text, or identify currency."
)


class Assistant:
    def __init__(self, router):
        self.router = router
        self.conversation_active = True     # False after "goodbye"; any new command reopens it

    def handle(self, source, command):
        """Return the reply text for one command, or None for nothing to say."""
        command = normalize(command)
        if not command:
            return None

        if is_farewell(command):
            self.conversation_active = False
            print("[SYSTEM] Conversation ended. Hazard alerts and safety keep running.")
            remember_reply(GOODBYE_REPLY)
            return GOODBYE_REPLY

        self.conversation_active = True

        if self.router.can_handle(command):
            reply = self.router.route(command)
            remember_reply(reply)
            return reply

        reply = find_response(command)
        if reply:
            print(f"\n[COMMAND] {command}")
            remember_reply(reply)
            return reply

        if source == "typed":
            return UNKNOWN_COMMAND_REPLY

        print(f"\n[VOICE] Not understood: {command}")
        return REPEAT_REPLY
