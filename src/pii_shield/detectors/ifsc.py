import re

from pii_shield.findings import Match

_RE = re.compile(r"(?<![A-Za-z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Za-z0-9])")


class IfscDetector:
    type = "IFSC"

    def find(self, text: str) -> list[Match]:
        return [Match(self.type, m.start(), m.end(), 0.8) for m in _RE.finditer(text)]
