import re

from pii_shield.detectors.base import context_pattern, has_context
from pii_shield.findings import Match

_RE = re.compile(r"(?<!\d)(?:(\+91|91|0)[ -]?)?([6-9]\d{4})([ -]?)(\d{5})(?!\d)")
_CTX = context_pattern(["phone", "mobile", "call", "whatsapp", "contact", "ph", "mob", "number"])


class PhoneDetector:
    type = "PHONE"

    def __init__(self, requires_context: bool = True) -> None:
        self._requires_context = requires_context

    def find(self, text: str) -> list[Match]:
        out = []
        for m in _RE.finditer(text):
            prefix, sep = m.group(1), m.group(3)
            bare = prefix is None and not sep
            ctx = has_context(text, m.start(), m.end(), _CTX, 30)
            if bare and self._requires_context and not ctx:
                continue
            if prefix == "+91":
                conf, strong = 0.95, True
            elif prefix:
                conf, strong = (0.95 if ctx else 0.85), ctx
            elif bare:
                conf, strong = (0.7 if ctx else 0.4), False
            else:
                conf, strong = (0.95 if ctx else 0.85), False
            out.append(Match(self.type, m.start(), m.end(), conf, strong))
        return out
