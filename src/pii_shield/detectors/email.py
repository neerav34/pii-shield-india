import re

from pii_shield.findings import Match

# Pragmatic, not RFC 5322: no quoted local parts, no IP-literal or IDN domains.
_RE = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?![A-Za-z0-9-])"
)


class EmailDetector:
    type = "EMAIL"

    def find(self, text: str) -> list[Match]:
        return [Match(self.type, m.start(), m.end(), 0.9) for m in _RE.finditer(text)]
