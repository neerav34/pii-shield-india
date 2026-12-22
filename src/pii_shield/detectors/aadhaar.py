import re

from pii_shield.detectors.base import context_pattern, has_context
from pii_shield.detectors.verhoeff import verhoeff_valid
from pii_shield.findings import Match

# One consistent separator; reject if glued to another 4-digit group (16-digit card numbers).
_RE = re.compile(r"(?<!\d)(?<!\d{4}[ -])[2-9]\d{3}([ -]?)\d{4}\1\d{4}(?!\d)(?![ -]\d{4}(?!\d))")
_CTX = context_pattern(["aadhaar", "aadhar", "uidai", "uid"])


class AadhaarDetector:
    type = "AADHAAR"

    def find(self, text: str) -> list[Match]:
        out = []
        for m in _RE.finditer(text):
            digits = re.sub(r"[ -]", "", m.group())
            if not verhoeff_valid(digits):
                continue
            ctx = has_context(text, m.start(), m.end(), _CTX, 40)
            out.append(Match(self.type, m.start(), m.end(), 0.99 if ctx else 0.9))
        return out
