import logging
import re
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from pii_shield.detectors.aadhaar import AadhaarDetector
from pii_shield.detectors.base import Detector
from pii_shield.detectors.email import EmailDetector
from pii_shield.detectors.ifsc import IfscDetector
from pii_shield.detectors.pan import PanDetector
from pii_shield.detectors.phone import PhoneDetector
from pii_shield.detectors.upi import DEFAULT_UPI_HANDLES, UpiDetector
from pii_shield.findings import Finding, RestoreStats
from pii_shield.mapping import DEFAULT_TOKEN_FORMAT, Mapping, validate_token_format
from pii_shield.resolve import PRIORITY, resolve
from pii_shield.stream import StreamRestorer

log = logging.getLogger("pii_shield")  # logs counts and spans only, never values
ALL_TYPES = frozenset(PRIORITY)
_BARE_WORD = re.compile(r"[A-Za-z0-9_]+")


def _ascii_digits(text: str) -> str:
    """Same-length copy with Devanagari, Arabic-Indic, fullwidth... digits mapped to 0-9.

    One character in, one out, so offsets found on the copy are valid in the original text.
    """
    if text.isascii():
        return text
    table = {
        ord(c): ord(str(unicodedata.decimal(c)))
        for c in set(text)
        if not c.isascii() and c.isdecimal()
    }
    return text.translate(table) if table else text


@dataclass(frozen=True)
class ShieldConfig:
    enabled_types: frozenset[str] = ALL_TYPES
    token_format: str = DEFAULT_TOKEN_FORMAT
    mobile_requires_context: bool = True
    case_insensitive_pan: bool = False
    upi_handles: frozenset[str] = DEFAULT_UPI_HANDLES
    on_unrestored_token: Literal["leave", "callback"] = "leave"
    unrestored_callback: Callable[[RestoreStats], None] | None = None

    def __post_init__(self) -> None:
        validate_token_format(self.token_format)
        unknown = self.enabled_types - ALL_TYPES
        if unknown:
            raise ValueError(f"unknown types in enabled_types: {sorted(unknown)}")
        if self.on_unrestored_token not in ("leave", "callback"):
            raise ValueError("on_unrestored_token must be 'leave' or 'callback'")
        if self.on_unrestored_token == "callback" and self.unrestored_callback is None:
            raise ValueError("on_unrestored_token='callback' needs unrestored_callback")


@dataclass(frozen=True)
class RedactResult:
    text: str
    mapping: Mapping
    findings: list[Finding]


@dataclass(frozen=True)
class BatchResult:
    texts: list[str]
    mapping: Mapping
    findings: list[Finding]


@dataclass
class Counters:
    """Plain in-process counters (not thread-safe). Never holds values."""

    redactions: Counter[str] = field(default_factory=Counter)
    unrestored_altered: int = 0
    unrestored_unknown: int = 0
    restore_calls: int = 0
    restore_seconds: float = 0.0


class Shield:
    def __init__(self, config: ShieldConfig | None = None) -> None:
        self.config = config or ShieldConfig()
        c = self.config
        every: list[Detector] = [
            AadhaarDetector(),
            PanDetector(c.case_insensitive_pan),
            UpiDetector(c.upi_handles),
            IfscDetector(),
            EmailDetector(),
            PhoneDetector(c.mobile_requires_context),
        ]
        self._detectors = [d for d in every if d.type in c.enabled_types]
        self.counters = Counters()

    def redact(self, text: str) -> RedactResult:
        b = self.redact_many([text])
        return RedactResult(b.texts[0], b.mapping, b.findings)

    def redact_many(self, texts: Sequence[str]) -> BatchResult:
        """One shared mapping; numbering follows order of first appearance across all texts."""
        mapping = Mapping(self.config.token_format)
        # Tokens the user already wrote literally must never be re-used (DECISIONS D2).
        reserved = {m.group(0) for t in texts for m in mapping.token_regex.finditer(t)}
        out_texts: list[str] = []
        findings: list[Finding] = []
        for idx, text in enumerate(texts):
            scan = _ascii_digits(text)  # detect on ASCII digits, redact from the original
            matches = resolve([m for d in self._detectors for m in d.find(scan)])
            parts: list[str] = []
            pos = 0
            for m in matches:
                tok = mapping.token_for(m.type, text[m.start : m.end], reserved)
                parts += (text[pos : m.start], tok)
                pos = m.end
                findings.append(Finding(m.type, m.start, m.end, tok, m.confidence, idx))
            parts.append(text[pos:])
            out_texts.append("".join(parts))
        counts = Counter(f.type for f in findings)
        self.counters.redactions.update(counts)
        log.debug("redacted %d spans in %d texts: %s", len(findings), len(texts), dict(counts))
        return BatchResult(out_texts, mapping, findings)

    def restore(self, text: str, mapping: Mapping) -> str:
        return self.restore_with_stats(text, mapping)[0]

    def restore_with_stats(self, text: str, mapping: Mapping) -> tuple[str, RestoreStats]:
        t0 = time.perf_counter()
        seen: set[str] = set()
        restored = unknown = 0

        def sub(m: re.Match[str]) -> str:
            nonlocal restored, unknown
            tok = m.group(0)
            val = mapping.lookup(tok)
            if val is None:
                unknown += 1
                return tok
            seen.add(tok)
            restored += 1
            return val

        out = mapping.token_regex.sub(sub, text)  # single pass: restored values are not rescanned
        altered = dropped = 0
        missing = [t for t in mapping.tokens() if t not in seen]
        if missing:
            words = set(_BARE_WORD.findall(text))
            for tok in missing:
                bare = re.sub(r"^\W+|\W+$", "", tok)
                if _BARE_WORD.fullmatch(bare) and bare in words:
                    altered += 1
                else:
                    dropped += 1
        stats = RestoreStats(restored, unknown, altered, dropped)
        return out, self._finish_restore(stats, time.perf_counter() - t0)

    def _finish_restore(self, stats: RestoreStats, seconds: float) -> RestoreStats:
        c = self.counters
        c.restore_calls += 1
        c.restore_seconds += seconds
        c.unrestored_altered += stats.altered
        c.unrestored_unknown += stats.unknown
        cb = self.config.unrestored_callback
        if (
            self.config.on_unrestored_token == "callback"
            and cb
            and (stats.altered or stats.unknown)
        ):
            cb(stats)
        return stats

    def stream_restorer(self, mapping: Mapping) -> StreamRestorer:
        return StreamRestorer(mapping, self)
