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


@dataclass(frozen=True)
class RestoreStats:
    restored: int = 0
    unknown: int = 0  # token-shaped text that is not in the mapping
    altered: int = 0  # mapping token returned without its delimiters, e.g. `PAN_1`
    dropped: int = 0  # mapping token absent from the text (informational: not an error)
