import re
from collections.abc import Iterable
from typing import Protocol

from pii_shield.findings import Match


class Detector(Protocol):
    type: str

    def find(self, text: str) -> list[Match]: ...


def context_pattern(words: Iterable[str]) -> re.Pattern[str]:
    # Letter boundaries (not \b) so `phone_number` and `"pan":` still count as context.
    alt = "|".join(re.escape(w) for w in words)
    return re.compile(rf"(?<![A-Za-z])(?:{alt})(?![A-Za-z])", re.IGNORECASE)


def has_context(text: str, start: int, end: int, pattern: re.Pattern[str], window: int) -> bool:
    return bool(
        pattern.search(text, max(0, start - window), start)
        or pattern.search(text, end, min(len(text), end + window))
    )
