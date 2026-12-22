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

## D4. Streaming hold-back uses the mapping's real tokens (spec 8, milestone 2)
Hold the longest buffer suffix that is a proper prefix of a token actually in the mapping.
Works for any token format and gives the smallest possible latency.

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
