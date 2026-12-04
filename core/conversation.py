"""
Conversation module for SightWise.

Handles basic communication between the user and the glasses:
greetings, small talk, time and date, and "repeat that".

Vision and mode commands (inside, outside, scan, read text, currency)
are NOT handled here. They are handled by core/command_router.py.
"""

import random
import re
from datetime import datetime

from modules.speech import phrases

NOTHING_TO_REPEAT = "I have nothing to repeat yet."

_last_reply = None


def remember_reply(text):
    """Store the last thing SightWise said, so 'repeat that' can say it again."""
    global _last_reply
    if text and text != NOTHING_TO_REPEAT:
        _last_reply = text


def normalize(text):
    """Lowercase and expand contractions so phrases match reliably."""
    text = text.lower().strip()
    text = text.replace("what's", "what is").replace("i'm", "i am")
    text = re.sub(r"\bwhats\b", "what is", text)
    return text


# The goodbye reply is a catalog phrase, so it plays from its pre-rendered clip.
GOODBYE_REPLY = phrases.text("sys_goodbye")

# Saying one of these (as the whole sentence) ends the CONVERSATION only (D17).
# It never stops the camera hazard alerts, the reflex or the range-sensor safety
# monitor: background speech must not be able to switch the safety layer off.
# The system itself is shut down only by the hardware button or a service stop.
# Whole sentence only, so "ok bye then" in a background conversation is ignored.
FAREWELLS = ["goodbye", "good bye", "bye", "bye bye", "see you", "see you later"]


def is_farewell(text):
    """True if the user said goodbye, e.g. 'goodbye' or 'bye bye sight wise'."""
    if not text:
        return False
    plain = normalize(text).strip(" .,!?")
    for name in (" sight wise", " sightwise"):
        if plain.endswith(name):
            plain = plain[: -len(name)]
    return plain in FAREWELLS


def get_current_time():
    """Current time in 12-hour format, e.g. 3:45 PM"""
    return datetime.now().strftime("%I:%M %p").lstrip("0")


def get_current_date():
    """Current date in readable format, e.g. Monday, March 3, 2026"""
    now = datetime.now()
    return f"{now.strftime('%A, %B')} {now.day}, {now.year}"


def _time():
    return f"The current time is {get_current_time()}."


def _date():
    return f"Today is {get_current_date()}."


def _joke():
    return random.choice([
        "Why do programmers prefer dark mode? Because light attracts bugs!",
        "Why did the computer go to the doctor? It caught a virus.",
        "I told my computer I needed a break, and now it will not stop sending me vacation ads.",
    ])


def _repeat():
    return _last_reply or NOTHING_TO_REPEAT


# (phrases, reply). A reply is a string, or a function that builds one.
# Phrases match as whole words anywhere in what the user said.
PATTERNS = [
    # Greetings
    (["good morning"],
     "Good morning! I am ready to assist you today."),
    (["good afternoon"],
     "Good afternoon! How can I help you?"),
    (["good evening"],
     "Good evening! What can I do for you?"),
    (["are you there", "are you listening", "hello there"],
     "Yes, I am here and listening. How can I help?"),
    (["hello", "hi", "hey"],
     "Hello! I am Sight Wise, your visual assistant. How can I help you today?"),

    # About SightWise
    (["how are you", "how are you doing"],
     "I am functioning perfectly and ready to assist you!"),
    (["what is your name", "who are you", "your name"],
     "My name is Sight Wise. I am your AI powered visual assistant."),
    (["who made you", "who created you", "who built you"],
     "I was created by a team of students (Anhar, Hammad and Ali) "
     "as a final year project to assist visually impaired individuals."),
    (["what can you do", "what are your capabilities", "your abilities"],
     "I can identify currency notes, detect objects around you "
     "indoors and outdoors, and read text for you."),
    (["help", "help me", "i need help"],
     "You can ask me to identify currency, detect objects around you, "
     "or read text. Tell me whether you are inside or outside first."),
    (["repeat that", "say it again", "say that again", "repeat please"],
     _repeat),

    # Time and date
    (["what time", "what is the time", "tell me the time",
      "current time", "time please"],
     _time),
    (["what day", "what date", "what is the date", "what is today",
      "tell me the date", "current date", "today's date", "todays date"],
     _date),

    # Small talk
    (["tell me a joke", "joke", "make me laugh"], _joke),
    (["thank you", "thanks"],
     "You are welcome! Is there anything else I can help you with?"),
    (["good job", "well done", "you are great", "you are awesome"],
     "Thank you so much! I am always here to help you."),
    (["i love you", "love you", "i adore you"],
     "That is very kind of you! I am always here to assist you."),
    (["i am tired", "i am exhausted", "tired"],
     "Please take some rest. I will be here when you need me."),
    (["i am hungry", "hungry"],
     "I hope you find something delicious to eat! "
     "Let me know if I can help you identify anything."),
]

# Very short words are only accepted when they are the WHOLE sentence.
# Otherwise "no" or "okay" inside someone else's conversation would
# trigger a reply.
EXACT_PATTERNS = [
    (["okay", "ok", "alright"],
     "Alright! Let me know if you need anything."),
    (["yes", "yeah", "yup", "sure"],
     "Okay, please go ahead."),
    (["no", "nope", "nah"],
     "Alright, let me know if you need anything else."),
]

# Longest phrases first, so specific phrases win over short ones.
_RULES = sorted(
    ((phrase, reply) for phrases, reply in PATTERNS for phrase in phrases),
    key=lambda rule: len(rule[0]),
    reverse=True,
)


def find_response(text):
    """Return a reply for casual conversation, or None if nothing matches."""
    if not text:
        return None

    text = normalize(text)
    plain = text.strip(" .,!?")

    if is_farewell(text):
        return GOODBYE_REPLY

    for phrases, reply in EXACT_PATTERNS:
        if plain in phrases:
            return reply

    for phrase, reply in _RULES:
        if re.search(r"\b" + re.escape(phrase) + r"\b", text):
            return reply() if callable(reply) else reply

    return None
