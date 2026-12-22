import re

from pii_shield.detectors.base import context_pattern, has_context
from pii_shield.findings import Match

_BODY = r"(?<![A-Za-z0-9])[A-Z]{3}[PCHFATBLJG][A-Z][0-9]{4}[A-Z](?![A-Za-z0-9])"
_STRICT = re.compile(_BODY)
_LOOSE = re.compile(_BODY, re.IGNORECASE)
_CTX = context_pattern(["pan", "permanent account"])


class PanDetector:
    type = "PAN"

    def __init__(self, case_insensitive: bool = False) -> None:
        # Case-insensitive matching raises false positives on ordinary 10-letter/digit words.
        self._re = _LOOSE if case_insensitive else _STRICT
        self._base = 0.5 if case_insensitive else 0.8

    def find(self, text: str) -> list[Match]:
        out = []
        for m in self._re.finditer(text):
            ctx = has_context(text, m.start(), m.end(), _CTX, 40)
            out.append(
                Match(self.type, m.start(), m.end(), round(self._base + (0.15 if ctx else 0.0), 2))
            )
        return out
