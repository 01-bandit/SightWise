"""Every voice command SightWise understands, in one place.

Three users of this list:
  * the speech recogniser (hardware/microphone.py): Vosk runs in GRAMMAR MODE with grammar(), so it
    can only answer with these phrases (or "[unk]" for anything else). A small fixed vocabulary is
    far more accurate than open dictation, and random talk comes out as "[unk]" instead of being
    forced into a wrong command;
  * the assistant (core/assistant.py): standby / wake-up phrases;
  * the printed command list for the user (tools/list_commands.py -> commands.txt).

The phrases themselves live next to the code that handles them (core/command_router.py,
core/conversation.py); this module only collects them, so they cannot drift apart.
"""
from core import command_router as router
from core import conversation

# Standby (2026-12-09, for presentations): after "standby", every voice command is ignored silently
# until a wake phrase. Obstacle beeps and hazard warnings keep running. "Sight wise" is two words
# because that is how the recogniser's dictionary knows it.
STANDBY_PHRASES = ["standby", "stand by", "sight wise standby", "sight wise stand by",
                   "go to sleep", "sleep mode"]
WAKE_PHRASES = ["sight wise wake up", "wake up sight wise", "sight wise resume"]

# Safety on/off (2026-12-10): the distance-sensor beeps (ultrasonic + side ToFs) off, e.g. to show
# camera detection without beeps, and back on. Always on again after a restart.
SAFETY_OFF_PHRASES = ["safety off", "sensors off", "turn off safety", "turn off the sensors", "beeps off"]
SAFETY_ON_PHRASES = ["safety on", "sensors on", "turn on safety", "turn on the sensors", "beeps on"]

# Navigation: "take me to <place>". The recogniser needs the place words in advance, so the common
# kinds of places are listed; the map search (modules/outdoor/navigation.py) finds the nearest one.
NAV_VERBS = ["take me to", "navigate to", "guide me to", "directions to"]
PLACES = ["the hospital", "hospital", "the pharmacy", "pharmacy", "the mosque", "mosque",
          "the market", "market", "the bank", "bank", "the park", "park", "the bus stop",
          "the metro station", "the university", "fast university", "the school", "school",
          "the restaurant", "the police station", "home"]

# Groups for the printed list: (title, phrases, what it does)
GROUPS = [
    ("Standby (for presentations)", STANDBY_PHRASES,
     "Stop answering voice commands. Beeps and hazard warnings keep working."),
    ("Wake up from standby", WAKE_PHRASES, "Start answering voice commands again."),
    ("Safety sensors off", SAFETY_OFF_PHRASES,
     "Stop the distance-sensor beeps (camera detection keeps working). On again after a restart."),
    ("Safety sensors on", SAFETY_ON_PHRASES, "Turn the distance-sensor beeps back on."),
    ("Outdoor mode", router.OUTDOOR_PHRASES, "Switch to the outdoor detector (cars, potholes, ...)."),
    ("Indoor mode", router.INDOOR_PHRASES, "Switch to the indoor detector (stairs, doors, ...)."),
    ("What is around me", router.SCAN_PHRASES, "Describe the objects the camera sees."),
    ("Read text", router.OCR_PHRASES, "Take a sharp photo and read the text aloud."),
    ("Identify currency", router.CURRENCY_PHRASES, "Name the Pakistani rupee note in front of the camera."),
    ("Navigation", [f"{v} {p}" for v in NAV_VERBS[:1] for p in PLACES] + router.NAV_CONTROL_PHRASES,
     "Walking directions with GPS (outdoors, needs a GPS fix)."),
    ("Conversation", [ph for phrases, _ in conversation.PATTERNS for ph in phrases]
     + [ph for phrases, _ in conversation.EXACT_PATTERNS for ph in phrases],
     "Greetings, time, date, repeat the last answer, small talk."),
    ("End the conversation", conversation.FAREWELLS, "Says goodbye. Safety alerts keep running."),
]


def all_phrases():
    """Every phrase, lowercase, without duplicates, in a stable order."""
    seen, out = set(), []
    for _, phrases, _ in GROUPS:
        for ph in phrases:
            ph = conversation.normalize(ph).replace("'", "")   # Vosk words have no apostrophes
            if ph and ph not in seen:
                seen.add(ph)
                out.append(ph)
    for v in NAV_VERBS:                                      # every verb with every place
        for p in PLACES:
            ph = f"{v} {p}"
            if ph not in seen:
                seen.add(ph)
                out.append(ph)
    return out


_PHRASE_SET = None


def phrase_set():
    """all_phrases() as a set, built once (it is checked for every utterance)."""
    global _PHRASE_SET
    if _PHRASE_SET is None:
        _PHRASE_SET = frozenset(all_phrases())
    return _PHRASE_SET


# Whisper's typical slips for short commands (2026-12-10 logs). Checked before fuzzy matching.
MISHEARD = {
    "50 off": "safety off", "fifty off": "safety off", "safety of": "safety off", "safe to off": "safety off",
    "safety of me": "safety off", "50 on": "safety on", "fifty on": "safety on", "safety own": "safety on",
    "safety owner": "safety on", "safe to on": "safety on", "fifty of": "safety off",
    "any thing in front of me": "what is in front of me", "please in front of me": "what is in front of me",
    "do you see anything in front": "what is in front of me", "what do you see in front": "what is in front of me",
}

# Commands that switch safety off or silence the assistant: matched exactly (or via MISHEARD) only.
PROTECTED = set(SAFETY_OFF_PHRASES) | set(STANDBY_PHRASES)

try:                                    # C++ fuzzy matching, ~0.03 ms per command on the Pi
    from rapidfuzz import fuzz as _fuzz
    from rapidfuzz import process as _process
except ImportError:                     # fallback: same scores (0-100) from the standard library
    _fuzz = _process = None
try:
    from jellyfish import metaphone as _metaphone
except ImportError:
    _metaphone = None


def _ratio(a, b):
    if _fuzz is not None:
        return _fuzz.ratio(a, b)
    import difflib
    return 100.0 * difflib.SequenceMatcher(None, a, b).ratio()


def _sound(text):
    """Metaphone code per word ("safety of" -> "SFT F"): words that sound alike get the same code."""
    if _metaphone is None:
        return text
    return " ".join(_metaphone(w) or w for w in text.split())


_SOUND_CACHE = {}


def _phrase_sounds():
    phrases = all_phrases()
    key = len(phrases)
    if _SOUND_CACHE.get("key") != key:
        _SOUND_CACHE.update(key=key, items=[(p, _sound(p)) for p in phrases])
    return _SOUND_CACHE["items"]


def _clean(text):
    return conversation.normalize(text).strip(" .,!?").replace("'", "")


def closest(text):
    """(closest command phrase, similarity 0-100) by spelling or by sound, whichever is higher."""
    t = _clean(text)
    if not t:
        return None, 0.0
    if t in MISHEARD:
        return MISHEARD[t], 100.0
    st = _sound(t)
    use_sound = len(t.split()) >= 2          # one word by sound is too loose ("you" sounds like "yeah")
    best, score = None, 0.0
    for p, sp in _phrase_sounds():
        sc = _ratio(t, p)
        if use_sound:
            sc = max(sc, _ratio(st, sp) - 5)    # sound match counts a little less than spelling
        if sc > score:
            best, score = p, sc
    return best, score


def match(text, cutoff=0.85):
    """Free text from Whisper -> the closest command phrase, or the text itself if none is close.

    Whisper writes real sentences ("What's in front of me?", "Read the text.") and small slips
    ("safety of", "50 off"). In order: exact phrase, known slip (MISHEARD), the most similar phrase by
    spelling or by sound (rapidfuzz ratio / metaphone codes, at least `cutoff` alike), the end of a
    command heard without its start. Anything else is returned unchanged: it is conversation, which
    the assistant answers with the small talk table or the local LLM.
    """
    t = _clean(text)
    if not t:
        return t
    phrases = all_phrases()
    if t in phrases:
        return t
    best, score = closest(t)
    # Single words need 92 % ("ready" was taken for "read"). Safety-off and standby are never fuzzy:
    # "city off" / "safely off" turned every beep off (review 2026-12-10); exact or a known slip only.
    need = max(100 * cutoff, 92) if len(t.split()) == 1 else 100 * cutoff
    if best is not None and score >= need and (best not in PROTECTED or score >= 100):
        return best
    # The end of a command heard without its start ("front of me", "anything in front of me" ->
    # "what is in front of me"): same last 3+ words, covering at least 60% of what was heard.
    tw = t.split()
    best_phrase, best_n = None, 0
    for p in phrases:
        pw = p.split()
        n = 0
        while n < min(len(pw), len(tw)) and pw[-1 - n] == tw[-1 - n]:
            n += 1
        if n >= 3 and n / len(tw) >= 0.6 and (n > best_n or (n == best_n and len(p) < len(best_phrase))):
            best_phrase, best_n = p, n
    if best_phrase in PROTECTED:
        return t
    return best_phrase or t


# "Please say that again" only for speech that was nearly a command (2026-12-10: it answered talk to
# other people 8 times). Below this similarity the speech is ignored silently.
NEAR_COMMAND = 70


def is_near_command(text):
    t = _clean(text)
    return t.startswith("sight wise") or closest(t)[1] >= NEAR_COMMAND


QUESTION_WORDS = {"what", "who", "whom", "whose", "why", "how", "when", "where", "which", "tell", "explain",
                  "can", "could", "is", "are", "do", "does", "did", "will", "would", "should", "define",
                  "describe", "give", "say"}


def is_question(text):
    """A real question for the LLM: at least 3 words, starting with a question word.

    Misheard commands and background talk ("book it out i believe", "i have got a bottle") are not,
    and used to cost 10-15 s of LLM time for "Sorry, I can't understand" (2026-12-10).
    """
    w = conversation.normalize(text).split()
    return len(w) >= 3 and w[0] in QUESTION_WORDS


def grammar():
    """Vosk grammar: the phrase list plus "[unk]", which absorbs everything else."""
    return all_phrases() + ["[unk]"]


def _matches(text, phrases):
    text = conversation.normalize(text).strip(" .,!?")
    return any(text == p for p in phrases)


def is_standby(text):
    return _matches(text, STANDBY_PHRASES)


def is_wake(text):
    return _matches(text, WAKE_PHRASES)


def is_safety_off(text):
    return _matches(text, SAFETY_OFF_PHRASES)


def is_safety_on(text):
    return _matches(text, SAFETY_ON_PHRASES)
