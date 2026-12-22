"""Regex-only baseline: the same shapes as pii_shield, WITHOUT checksum, context rules or allowlist.

Only those three things are removed. Boundaries, formats and overlap resolution are the same, so
the comparison isolates what validation adds.
"""

import re

from pii_shield.findings import Match
from pii_shield.resolve import resolve

_PATTERNS = {
    "AADHAAR": r"(?<!\d)(?<!\d{4}[ -])[2-9]\d{3}([ -]?)\d{4}\1\d{4}(?!\d)(?![ -]\d{4}(?!\d))",
    "PAN": r"(?<![A-Za-z0-9])[A-Z]{3}[PCHFATBLJG][A-Z][0-9]{4}[A-Z](?![A-Za-z0-9])",
    "PHONE": r"(?<!\d)(?:(?:\+91|91|0)[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)",
    "UPI": r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._-]{2,64}@[A-Za-z]+(?![A-Za-z0-9]|\.[A-Za-z0-9])",
    "IFSC": r"(?<![A-Za-z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Za-z0-9])",
    "EMAIL": r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?![A-Za-z0-9-])",
}
_COMPILED = {t: re.compile(p) for t, p in _PATTERNS.items()}


def find(text: str) -> list[tuple[str, int, int]]:
    matches = [
        Match(t, m.start(), m.end()) for t, rx in _COMPILED.items() for m in rx.finditer(text)
    ]
    return [(m.type, m.start, m.end) for m in resolve(matches)]
