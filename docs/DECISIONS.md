# Decisions

Where the spec was ambiguous or improvable, the choice made and why. All synthetic data only.

## D1. Enclosing match beats enclosed match (spec 5.7)
Type priority alone splits `ABCPE1234F@x.com` (PAN inside an email) or a UPI ID whose local part
is a valid Aadhaar. Resolution order: (1) drop any match strictly contained in a longer match,
(2) among remaining overlaps prefer a "strong" match, then type priority
(Aadhaar > PAN > UPI > IFSC > Email > Phone), then longer span, then earlier start.

## D2. Token collisions with literal input (spec 6, 10.3)
If the input already contains a string equal to a token we would generate (`[PAN_1]`), that number
is skipped so restore never rewrites text the user wrote. Numbering stays deterministic.

## D3. Mapping key is the exact surface string (spec 6)
`+91 98765 43210` and `9876543210` get different tokens. Sharing a token would make
`restore(redact(x).text) == x` false for the second form.

## D4. Streaming hold-back follows the token format's shape (spec 8, milestone 2)
Hold the longest suffix (within a window of about twice the longest token) that could still grow
into a token of the configured format, derived from `token_format`, so it works for any format.
Known-token prefixes alone are not enough: the model may invent `[PAN_99]`, which must still be held
whole so it is counted as `unknown`, and a delimiter-less `PAN_1` can grow into `PAN_12`.
A cut never splits a token-shaped match, and one emitted character is kept for lookbehind.
Limit: output text always equals `restore(full)`. The `unknown` count is exact for delimited formats
(`[PAN_1]`). With delimiter-less formats (`PAN_1`) a word longer than the window can be miscounted
as unknown, because its end is not seen before it is emitted. Measured: 1 in 60,000 adversarial
random strings, always count-only, never text.

## D5. Phone vs Aadhaar (spec 5.7)
A phone match with a `+91` prefix, or a `91`/`0` prefix plus a context word, is "strong" and wins
over a same-span Aadhaar match. Without that evidence Aadhaar still wins.

## D6. UPI vs email boundary (spec 5.4)
The UPI handle must not be followed by `.` plus an alphanumeric, so `name@ybl.com` is an email.

## D7. Middleware is pure ASGI (spec 4, milestone 2)
`BaseHTTPMiddleware` buffers streaming responses. Content-Length is recomputed for the rewritten
request. Compressed upstream responses cannot be restored, so Accept-Encoding is set to identity.

## D8. Finding positions (spec 4)
`Finding.start/end` are offsets in the original string at `source_index` (position in the list
given to `redact_many`; 0 for `redact`).

## D9. Benchmark honesty (spec 11, milestone 3)
Gold labels come from our own generator, so results favour the rules the generator mirrors.
RESULTS.md says so, and a small independently written set is added. Presidio needs a spaCy model;
the smallest is pinned and recorded.

## D10. Unrestored-token stats (spec 7.2)
`altered`: bare form (`PAN_1`) appears in the response without its delimiters.
`unknown`: token-shaped text that is not in the mapping.
`altered` is only detected when the bare form is a plain word (letters, digits, underscore), the
same rule in streaming and non-streaming restore; other formats count such tokens as dropped.
`dropped`: mapping tokens absent from the response. Informational only, because a model is free to
not mention a value, so it never triggers the callback.

## Smaller choices
- Context words are matched with letter boundaries, not `\b`, so `phone_number` and `"pan":` work.
- Aadhaar groups must use one consistent separator, and a match is rejected if it is directly
  adjacent to another 4-digit group (avoids slicing 16-digit card numbers).
- `Match` stores spans only, never the matched text, so it cannot leak through repr or logs.
- Counters are plain in-process integers, not thread-safe; documented.
- Known limit: the spec's phone context word `number` also matches "order number 9876543210",
  so that bare number is redacted. Kept as specified; measured in the benchmark (milestone 3).
- SSE: one StreamRestorer per (choice index, delta field), so `refusal`, `reasoning` and `content` streams stay
  independent. If the finishing chunk already carries text, held text is appended to it (order
  preserved); otherwise a synthetic chunk with the original id/model/index precedes it.
- Middleware: `x-pii-shield-redactions` counts distinct values redacted (mapping size), never values.
  A non-JSON request body is forwarded unchanged. Bodies over `max_body_bytes` (8 MiB) get a 413.
  Responses with a non-identity `Content-Encoding` are passed through unrestored.
- The middleware module imports no web framework; the `fastapi` extra is only for the demo and tests.

## D11. Non-ASCII digits (added after milestone 4)
Detection runs on a same-length copy in which every non-ASCII decimal digit (Devanagari, Arabic-Indic,
fullwidth, ...) is replaced by its ASCII value. One character in, one out, so spans found on the copy
are valid offsets in the original; the mapping stores the original text, so restore returns exactly
what the user typed. Non-decimal digits such as `²` or `①` are left alone. Words and letters are not
transliterated. ASCII-only text takes a fast path (`str.isascii`).
