"""Write the list of SightWise voice commands to a text file (default: ../commands.txt, next to the repo).

    python tools/list_commands.py [OUTPUT]

The list comes from core/commands.py, the same source the speech recogniser's grammar is built from,
so the file always matches what the glasses actually understand.
"""
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root

from core import commands  # noqa: E402

HEADER = """SIGHTWISE VOICE COMMANDS
========================
Speak clearly, about one arm's length from the glasses, and wait for the answer before the next
command. Say a phrase exactly as written: the recogniser only knows these phrases. Anything else
is ignored silently (no "please say that again" for background talk).
Longer phrases are recognised more reliably than one-word ones: say "what is in front of me"
rather than "scan", "read text" rather than "read".

Obstacle beeps (left / right / ahead) and hazard warnings ("chair ahead") are automatic and need
no command. They keep working in standby and after "goodbye".
"""


def render():
    out = [HEADER]
    for title, phrases, what in commands.GROUPS:
        out.append(f"\n{title.upper()}\n  {what}")
        uniq = list(dict.fromkeys(phrases))
        out.append(textwrap.fill(" | ".join(f'"{p}"' for p in uniq), width=100,
                                 initial_indent="    ", subsequent_indent="    "))
    out.append("\nNAVIGATION PLACES (use after: " + ", ".join(f'"{v}"' for v in commands.NAV_VERBS) + ")")
    out.append(textwrap.fill(", ".join(commands.PLACES), width=100, initial_indent="    ",
                             subsequent_indent="    "))
    out.append("\nPRESENTATION TIP: say \"sight wise standby\" before you start explaining, and \"sight wise wake up\"\n"
               "when you want to demonstrate a command. (Short one-word commands like \"scan\" or \"standby\"\n"
               "are misheard more often than the longer phrases.)\n")
    return "\n".join(out)


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "commands.txt"
    target.write_text(render())
    print(f"wrote {target} ({len(commands.all_phrases())} phrases)")
