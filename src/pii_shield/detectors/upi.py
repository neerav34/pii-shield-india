import re
from collections.abc import Iterable

from pii_shield.findings import Match

# Must be maintained: new PSP handles appear over time. Extend via ShieldConfig.upi_handles.
DEFAULT_UPI_HANDLES = frozenset(
    "okaxis oksbi okhdfcbank okicici ybl ibl axl paytm apl upi ptyes pthdfc ptsbi pty fbl "
    "waaxis wahdfcbank waicici wasbi abfspay freecharge airtel jio okbizaxis".split()
)

# The handle may not be followed by `.alnum`: `name@ybl.com` is an email, not a UPI ID.
_RE = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._-]{2,64}@([A-Za-z]+)(?![A-Za-z0-9]|\.[A-Za-z0-9])"
)


class UpiDetector:
    type = "UPI"

    def __init__(self, handles: Iterable[str] = DEFAULT_UPI_HANDLES) -> None:
        self._handles = frozenset(h.lower() for h in handles)

    def find(self, text: str) -> list[Match]:
        return [
            Match(self.type, m.start(), m.end(), 0.9)
            for m in _RE.finditer(text)
            if m.group(1).lower() in self._handles
        ]
