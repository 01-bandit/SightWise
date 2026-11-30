"""Step 1 patch for core/command_router.py.

Run from ~/sightwise:  python patch_router.py

- Makes phrase matching whole-word only, so "read" no longer matches "ready"
- Adds can_handle() so main.py can tell vision commands from small talk

A backup is saved as core/command_router.py.bak
"""

import shutil
from pathlib import Path

ROUTER = Path("core/command_router.py")

if not ROUTER.exists():
    raise SystemExit("Run this from ~/sightwise (core/command_router.py not found).")

source = ROUTER.read_text()

if "def can_handle" in source:
    raise SystemExit("Router is already patched, nothing to do.")

OLD_MATCH = "return any(phrase in command for phrase in phrases)"
ANCHOR = "    def is_outdoor_command(self, command):"

matchers = source.count(OLD_MATCH)
if matchers != 3 or source.count(ANCHOR) != 1:
    raise SystemExit("Router does not look as expected, no changes made.")

HELPERS = r'''    def can_handle(self, command):
        """True if this is a mode, currency, OCR or scan command."""
        command = command.lower().strip()
        return (
            self.is_outdoor_command(command)
            or self.is_indoor_command(command)
            or self.is_currency_command(command)
            or self.is_ocr_command(command)
            or self.is_scan_command(command)
        )

    @staticmethod
    def _has_phrase(command, phrases):
        """Whole-word match, so 'read' does not match 'ready'."""
        return any(
            re.search(r"\b" + re.escape(phrase) + r"\b", command)
            for phrase in phrases
        )

'''

shutil.copy(ROUTER, "core/command_router.py.bak")

source = source.replace(OLD_MATCH, "return self._has_phrase(command, phrases)")
source = source.replace(ANCHOR, HELPERS + ANCHOR)

if not source.startswith("import re"):
    source = "import re\n\n\n" + source

ROUTER.write_text(source)
print(f"Router patched ({matchers} matchers updated). Backup: core/command_router.py.bak")
