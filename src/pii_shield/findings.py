"""Span records. They never carry the matched text, so repr/logging cannot leak it."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Match:
    type: str
    start: int
    end: int
    confidence: float = 1.0
    # Strong evidence (e.g. explicit +91 prefix) wins over type priority; see docs/DECISIONS.md D5.
    strong: bool = False


@dataclass(frozen=True, slots=True)
class Finding:
    type: str
    start: int
    end: int
    token: str
    confidence: float
    source_index: int = 0
