# Design

## Data flow

```
request JSON ──► redact_chat_request ──► upstream LLM
                    │  (one Mapping per request)             │
                    ▼                                        ▼
                Mapping (memory only) ◄── restore_chat_response / SSERestorer ◄── response
```

`Shield.redact_many(texts)` runs every enabled detector over every text, resolves overlaps, and
swaps each surviving span for a token. One `Mapping` is shared by all texts of a request, so the
same value gets the same token everywhere in the conversation.

## Modules

| module | role |
|---|---|
| `detectors/*` | one small class per identifier: `find(text) -> [Match]`; spans only, never the value |
| `resolve.py` | choose a non-overlapping set of matches (D1, D5 in `DECISIONS.md`) |
| `mapping.py` | token <-> value, numbering, token regex built from `token_format` |
| `shield.py` | `Shield`, `ShieldConfig`, redact / restore / stats / counters |
| `stream.py` | `StreamRestorer`: incremental restore |
| `openai.py` | chat request/response helpers and `SSERestorer` / `restore_sse_stream` |
| `middleware.py` | pure-ASGI middleware, no framework import |

## Detection

Rules and the reasoning behind each are in the README (supported identifiers) and `DECISIONS.md`.
In short: Aadhaar needs a valid Verhoeff checksum; PAN is format plus an optional context boost;
mobile numbers need a prefix, a separator or a context word; UPI handles come from an allowlist;
IFSC and email are format only.

Overlap resolution: (1) a match strictly inside a longer one is dropped, so a PAN-shaped local part
never splits an email; (2) among the rest, a "strong" match wins, then type priority
(Aadhaar > PAN > UPI > IFSC > Email > Phone), then the longer span, then the earlier start.

## Tokens

Default `[{TYPE}_{N}]`, numbered per type in order of first appearance. A literal token already
present in the input is never reused (its number is skipped), so `restore(redact(x)) == x`.
The mapping key is the exact surface string, so two spellings of one phone number get two tokens.

## Streaming restore

Goal: for every chunking, `"".join(feed(c) ...) + flush() == restore(full)`.

`feed` appends to a buffer, finds token matches, and decides how much is safe to emit:

1. hold the longest suffix that could still grow into a token of the configured format (a regex
   derived from `token_format`, searched in a window of about twice the longest token);
2. never cut through a token-shaped match;
3. keep one already-emitted character so lookbehind rules still apply.

Text before the cut is emitted with known tokens replaced; the rest waits. `flush` emits the rest
unchanged. The held tail is bounded by the window, so latency is bounded and unrelated text is
emitted immediately.

The property tests check this with hypothesis (four token formats, random chunkings, empty chunks,
every single split point, one-character chunks).

## SSE

One `StreamRestorer` per (choice index, delta field). When a choice finishes, its held text is
emitted before the finish event: appended to that chunk if it already carries text, otherwise in a
synthetic chunk that keeps the original `id`, `model` and choice index. `[DONE]` passes through
after a final flush of every restorer.

## Testing

Unit tests per detector (positives, formats, boundaries, hard negatives), Verhoeff vectors and
properties, round trip, no-overlap and determinism properties, streaming equivalence, an exact SSE
transcript, middleware tests with a fake upstream, a log-leak test, and tests for the benchmark
generator and metrics.
