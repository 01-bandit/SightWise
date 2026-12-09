"""General conversation with a small local LLM (2026-12-09).

llama.cpp's llama-server runs as its own service on the Pi (systemd/sw-llm.service) with a small
quantized model (Qwen2.5-0.5B-Instruct, 4-bit, ~400 MB RAM). This client talks to its
OpenAI-compatible endpoint /v1/chat/completions over HTTP on localhost, with the standard library
only (no new Python dependency).

When it is used: only for voice input that is NOT a command and NOT in the small-talk table
(core/assistant.py). Commands, hazard alerts and beeps never depend on it.

Safety rules (system prompt + post-processing): a 0.5B model is fluent but often wrong, and it
cannot see. It must not describe surroundings, give directions, say something is safe, or name
medicines or doses; for those it points to the glasses' own commands. Replies are cut to two
sentences and stripped of lists/markdown/emoji, because they are spoken aloud.
"""
import json
import re
import urllib.error
import urllib.request

import config

SYSTEM_PROMPT = (
    "You are Sight Wise, the voice assistant inside smart glasses worn by a blind person. "
    "Answer in one or two short, friendly sentences of plain spoken English. No lists, no markdown, no emoji. "
    "You cannot see anything: never describe the surroundings, never give walking directions, never say "
    "whether something is safe, and never name medicines or doses. For those, say: please use the command "
    "'what is in front of me' or 'read text', or ask someone nearby. If you are not sure, say you don't know."
)

# Topics the model must not answer even if it tries (checked on the user's words).
BLOCKED = re.compile(r"\b(medicines?|medications?|tablets?|pills?|capsules?|doses?|dosage|mg|syrup|"
                     r"cross(ing)? the road|is it safe|safe to|where is the door|which way|turn left|turn right)\b")
BLOCKED_REPLY = ("I can't answer that safely. Please use the command what is in front of me, "
                 "or read text, or ask someone nearby.")


def tidy(text, max_sentences=2):
    """Model output -> something good to speak: no markdown/emoji, at most two sentences."""
    text = re.sub(r"[*_#`>|\[\]]", "", text)
    text = re.sub(r"[^\x00-\x7F]+", "", text)            # emoji and other symbols TTS reads badly
    text = " ".join(text.split())
    parts = re.split(r"(?<=[.!?])\s+", text)
    return " ".join(parts[:max_sentences]).strip()


class LocalLLM:
    def __init__(self, url=None, timeout_s=None, max_tokens=None, opener=urllib.request.urlopen):
        self.url = (url or config.LLM_URL).rstrip("/")
        self.timeout_s = config.LLM_TIMEOUT_S if timeout_s is None else timeout_s
        self.max_tokens = max_tokens or config.LLM_MAX_TOKENS
        self._open = opener
        self.history = []                                   # last few turns, for follow-up questions

    def available(self):
        try:
            with self._open(self.url + "/health", timeout=1.0) as r:
                return r.status == 200
        except (urllib.error.URLError, OSError, ValueError):
            return False

    def reply(self, text):
        """Spoken answer for `text`, or None if the server is down or too slow."""
        if BLOCKED.search(text.lower()):
            return BLOCKED_REPLY
        messages = [{"role": "system", "content": SYSTEM_PROMPT}] + self.history[-4:] + \
                   [{"role": "user", "content": text}]
        body = json.dumps({"messages": messages, "max_tokens": self.max_tokens, "temperature": 0.3,
                           "stream": False}).encode()
        req = urllib.request.Request(self.url + "/v1/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"})
        from modules.alerts.speech_gate import GATE
        try:
            with GATE.busy(), self._open(req, timeout=self.timeout_s) as r:   # detection pauses meanwhile
                data = json.loads(r.read())
            answer = tidy(data["choices"][0]["message"]["content"])
        except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError) as e:
            print(f"[LLM] no answer: {type(e).__name__}: {e}")
            return None
        if not answer:
            return None
        self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": answer}]
        return answer
