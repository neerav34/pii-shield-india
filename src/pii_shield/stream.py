import re
import time
from typing import TYPE_CHECKING

from pii_shield.findings import RestoreStats
from pii_shield.mapping import Mapping

if TYPE_CHECKING:
    from pii_shield.shield import Shield

_WORD = re.compile(r"[A-Za-z0-9_]+")


def _extendable_regex(fmt: str) -> re.Pattern[str]:
    """Matches a suffix that could still grow into a token of this format (anchored at the end).

    `[PAN_1` is extendable; `[PAN_1]` is not (closed format); `PAN_1` is (digits may follow).
    """
    parts = [p for p in re.split(r"(\{TYPE\}|\{N\})", fmt) if p]

    def build(i: int) -> str:
        p, last = parts[i], i == len(parts) - 1
        if p in ("{TYPE}", "{N}"):
            cls = "[A-Z]+" if p == "{TYPE}" else "[0-9]+"
            return cls if last else f"{cls}(?:{build(i + 1)})?"
        alts = [re.escape(p[:j]) for j in range(len(p) - 1, 0, -1)]
        if not last:
            alts.insert(0, f"{re.escape(p)}(?:{build(i + 1)})?")
        return "(?:" + "|".join(alts) + ")" if alts else "(?!)"

    body = build(0)
    if fmt.startswith("{TYPE}"):
        body = r"(?<![A-Za-z0-9_])" + body
    return re.compile(body + r"\Z")


class StreamRestorer:
    """Incremental restore. For any chunking, join(feed(c)...) + flush() == restore(full text).

    Held back after each feed (docs/DECISIONS.md D4): the longest suffix that could still grow into
    a token of the configured format (bounded by a window of about twice the longest token), and
    never a cut through a match. One character of already-emitted text is kept so lookbehind rules
    still see it.
    """

    def __init__(self, mapping: Mapping, shield: "Shield | None" = None) -> None:
        self._mapping = mapping
        self._re = mapping.token_regex
        self._shield = shield
        toks = mapping.tokens()
        self._tokens = toks
        self._ext = _extendable_regex(mapping.token_format)
        self._window = 2 * max((len(t) for t in toks), default=8) + 8
        self._bare: dict[str, str] = {}
        for t in toks:
            b = re.sub(r"^\W+|\W+$", "", t)
            if b and _WORD.fullmatch(b):
                self._bare[b] = t
        self._max_bare = max((len(b) for b in self._bare), default=0)
        self.peak_held = 0  # longest held-back tail seen, for the benchmark
        self.stats = RestoreStats()  # stats of the last finished stream
        self._reset()

    def _reset(self) -> None:
        self._buf = ""
        self._ctx = ""
        self._seen: set[str] = set()
        self._bare_seen: set[str] = set()
        self._restored = 0
        self._unknown = 0
        self._word_tail = ""
        self._tail_dead = False
        self._elapsed = 0.0

    def feed(self, chunk: str) -> str:
        if not chunk:
            return ""
        t0 = time.perf_counter()
        self._buf += chunk
        out = self._drain(final=False)
        self._elapsed += time.perf_counter() - t0
        return out

    def flush(self) -> str:
        """Call once at the end. Held text that never became a token is emitted unchanged."""
        t0 = time.perf_counter()
        out = self._drain(final=True)
        self._elapsed += time.perf_counter() - t0
        missing = [t for t in self._tokens if t not in self._seen]
        altered = sum(1 for t in missing if t in self._bare_seen)
        self.stats = RestoreStats(self._restored, self._unknown, altered, len(missing) - altered)
        if self._shield is not None:
            self._shield._finish_restore(self.stats, self._elapsed)
        self._reset()
        return out

    def _drain(self, final: bool) -> str:
        buf = self._buf
        if not buf:
            if final:
                self._scan_words("", True)
            return ""
        s = self._ctx + buf
        off = len(self._ctx)
        matches = list(self._re.finditer(s, off))
        cut = len(buf)
        if not final:
            held = self._ext.search(s, max(off, len(s) - self._window))
            if held:
                cut = held.start() - off
            for m in matches:
                if m.start() - off < cut < m.end() - off:
                    cut = m.start() - off
                    break
        out: list[str] = []
        pos = 0
        for m in matches:
            a, b = m.start() - off, m.end() - off
            if b > cut:
                break
            tok = m.group(0)
            val = self._mapping.lookup(tok)
            out.append(buf[pos:a])
            if val is None:
                self._unknown += 1
                out.append(tok)
            else:
                self._restored += 1
                self._seen.add(tok)
                out.append(val)
            pos = b
        out.append(buf[pos:cut])
        self._scan_words(buf[:cut], final)
        if cut:
            self._ctx = buf[cut - 1]
        self._buf = buf[cut:]
        self.peak_held = max(self.peak_held, len(self._buf))
        return "".join(out)

    def _scan_words(self, seg: str, final: bool) -> None:
        """Track mapping tokens that came back as bare words (`PAN_1`), across chunk boundaries."""
        if not self._bare or (not seg and not final):
            return
        text = self._word_tail + seg
        had_tail = bool(self._word_tail)
        tail, dead_next = "", False
        for m in _WORD.finditer(text):
            w = m.group()
            is_dead = self._tail_dead and m.start() == 0 and not had_tail
            if m.end() == len(text) and not final:
                if is_dead or len(w) > self._max_bare:
                    dead_next = True  # too long to be any token; ignore until it ends
                else:
                    tail = w
                continue
            t = None if is_dead else self._bare.get(w)
            if t:
                self._bare_seen.add(t)
        self._word_tail, self._tail_dead = tail, dead_next
