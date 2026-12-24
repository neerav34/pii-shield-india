# pii-shield-india

Reversible, streaming-safe redaction of personal identifiers before text goes to an LLM, with a
dependency-free core. **This reduces exposure; it is not a compliance guarantee.**

Detecting Indian identifiers is not new: Microsoft Presidio ships PAN and Aadhaar recognizers. What
this project adds is the round trip around detection:

1. **Reversible tokens made for LLM calls.** Each value becomes a stable token like `[PAN_1]`, the same
   value gets the same token across a whole conversation, and the model's answer is put back.
2. **Streaming-safe restore.** A token split across SSE chunks (`"[PA"` then `"N_1]"`) is restored
   correctly. Tests check that streamed output equals non-streaming restore for every chunking.
3. **Light and gateway-native.** The core uses only the Python standard library, needs no NLP model,
   and ships OpenAI-compatible request, response and SSE helpers plus a pure-ASGI middleware.
4. **A reproducible benchmark** against a regex-only baseline and Presidio, with the limits stated.

Status: Python 3.10+. Install from PyPI:

```
pip install pii-shield-india
```

To track the latest commit instead (pin a commit in production):

```
pip install "git+https://github.com/neerav34/pii-shield-india.git"
```

or from a clone with `pip install -e .` (extras: `[fastapi]`, `[bench]`, `[dev]`).

**Try it without installing:** the [in-browser demo](https://neerav34.github.io/pii-shield-india/demo/) runs entirely on your machine. Use fake data only.

## Quickstart (synthetic values only)

```python
from pii_shield import Shield

shield = Shield()
r = shield.redact("My PAN is ABCPE1234F and mobile +91 98765 43210")
r.text  # 'My PAN is [PAN_1] and mobile [PHONE_1]'
r.mapping  # Mapping(tokens=2, by_type={'PAN': 1, 'PHONE': 1})   (values never shown)
shield.restore("Verified [PAN_1].", r.mapping)  # 'Verified ABCPE1234F.'

# One shared mapping for a whole chat history
batch = shield.redact_many(["text a", "text b"])

# Streaming: tokens split across chunks are restored
rs = shield.stream_restorer(r.mapping)
out = "".join(rs.feed(c) for c in ["Verified [PA", "N_1] and call [PHONE", "_1]."]) + rs.flush()
# 'Verified ABCPE1234F and call +91 98765 43210.'
```

OpenAI-compatible helpers:

```python
from pii_shield.openai import redact_chat_request, restore_chat_response, restore_sse_stream

body2, mapping = redact_chat_request(body, shield)  # messages[].content, str or text parts
# restores choices[].message: content, refusal, reasoning
resp2 = restore_chat_response(resp, mapping, shield)
async for line in restore_sse_stream(upstream_lines, mapping, shield):
    ...
```

ASGI middleware (no framework import; works with FastAPI/Starlette):

```python
from pii_shield.middleware import PIIShieldMiddleware

app.add_middleware(PIIShieldMiddleware, shield=Shield(), paths=["/v1/chat/completions"])
```

`paths` takes exact paths or `*` patterns (for example `/openai/deployments/*/chat/completions`),
compared against the full request path.

It redacts the JSON request body of matching POST paths, restores JSON responses, and restores SSE
responses line by line without buffering the stream. It adds `x-pii-shield-redactions: <n>`
(distinct values redacted, never the values) unless `add_header=False`.

Try it: `python examples/fastapi_demo.py` prints what the upstream receives and what the client
gets back (needs `pip install -e ".[fastapi]"`). Gateway wiring, middleware order and caching
notes: [examples/gateway_integration.md](examples/gateway_integration.md).

## Supported identifiers and exact rules

| type | rule |
|---|---|
| Aadhaar | 12 digits, first digit 2-9, optional groups of 4 with one consistent space or hyphen, **Verhoeff checksum must pass**, not glued to another 4-digit group |
| PAN | `AAAPA1234A` shape (4th letter in `P C H F A T B L J G`), uppercase only by default (`case_insensitive_pan=True` to relax; more false positives). `pan` / `permanent account` within 40 chars raises confidence only |
| Mobile | 10 digits starting 6-9, optional `+91`, `91` or `0` prefix, optional single space or hyphen after the prefix or after the first 5 digits. A bare number with no prefix and no separator needs a context word (`phone`, `mobile`, `call`, `whatsapp`, `contact`, `ph`, `mob`, `number`) within 30 chars (`mobile_requires_context=False` to disable) |
| UPI ID | `local@handle`, local part 2-64 of `A-Za-z0-9._-`, handle letters only, must be in an allowlist (`upi_handles`; the default list needs maintenance). `name@ybl.com` is an email, not a UPI ID |
| IFSC | `AAAA0XXXXXX`, uppercase only, no checksum exists |
| Email | pragmatic `local@domain.tld`, not RFC-complete |

Digits written in other scripts (Devanagari, Arabic-Indic, fullwidth) are recognised too, and
restored exactly as typed.

Overlaps: a match inside a longer one is dropped (a PAN-shaped local part never splits an email);
otherwise a strongly evidenced match wins, then Aadhaar > PAN > UPI > IFSC > Email > Phone, then
the longer span. Details and the reasons are in [docs/DECISIONS.md](docs/DECISIONS.md).

## Results

<!-- RESULTS:START -->
Seed 1234, 5000 generated texts (macro-F1 on generated data; see limits in RESULTS.md).

| system | entities | macro-F1 exact | macro-F1 overlap |
|---|---|---:|---:|
| pii_shield | all six | 0.930 | 0.930 |
| regex baseline | all six | 0.916 | 0.916 |
| pii_shield | PAN, AADHAAR, EMAIL | 0.985 | 0.985 |
| regex baseline | PAN, AADHAAR, EMAIL | 0.924 | 0.924 |
| Presidio (cutoff 0.0) | PAN, AADHAAR, EMAIL | 0.871 | 0.871 |
| Presidio (cutoff 0.4) | PAN, AADHAAR, EMAIL | 0.985 | 0.985 |

| system | 1 KB p50 ms | 100 KB p50 ms |
|---|---:|---:|
| pii_shield | 0.225 | 21.250 |
| regex baseline | 0.162 | 16.320 |
| Presidio (cutoff 0.0) | 25.457 | 4842.264 |
<!-- RESULTS:END -->

Full tables, setup, versions, machine and the exact commands: [bench/results/RESULTS.md](bench/results/RESULTS.md).
Regenerate with `python -m bench.run --update-readme` (needs `pip install -e ".[bench]"` and
`python -m spacy download en_core_web_sm`).

What the numbers say, and what they do not:

- **The dataset is generated by the same author as the rules.** Scores show how the rules do on
  what their author anticipated. They are not an estimate of accuracy on real traffic.
- **Against the regex-only baseline**, adding the checksum, context rules and allowlist raised
  precision (macro 0.949 vs 0.871) and lowered recall (0.925 vs 0.979) on the generated data. The
  recall loss comes from cases the rules skip on purpose (lowercase PAN, bare phone numbers with no
  context word, unlisted UPI handles). Spurious detections on texts with no identifiers: 127.0 vs
  454.2 per 1,000 texts.
- **Against Presidio**, on the three entities both support (PAN, Aadhaar, email), Presidio at a 0.4
  score cutoff **tied** this project on macro-F1 (0.985 each) and had higher recall (1.000 vs 0.971);
  this project had higher PAN precision (1.000 vs 0.960). At Presidio's default cutoff of 0.0 its PAN
  precision was 0.470. The cutoff of 0.4 was my choice and was not tuned. Presidio is far
  more flexible in what it can detect; this comparison covers only three entities.
- **Speed**: this project is slower than the plain regex baseline (table above). Presidio ran a
  full NLP pipeline, so its much lower throughput is not a like-for-like comparison.
- **Streaming overhead** is measured in RESULTS.md (per-chunk latency and peak held-back length).

## Choosing a token format

The default is `[{TYPE}_{N}]`. Set `ShieldConfig(token_format=...)`; it must contain `{TYPE}` and
`{N}` once each.

- Square brackets are visually distinct and easy to restore reliably, but can collide with Markdown
  link syntax in the model's output. Unknown look-alikes such as `[link]` are left untouched.
- Delimited formats like `<<{TYPE}:{N}>>` avoid the Markdown collision.
- Delimiter-less formats like `{TYPE}_{N}` work, but a token can fuse with neighbouring letters or
  digits, and in streaming the unknown-token count can be off for very long words
  (see D4 in DECISIONS.md).

I have not measured how reliably different models copy each format. Test with your own model.

## Limitations and threat model

- Rule-based: it misses names, addresses, free-text identifiers, unusual formats and anything the
  rules skip on purpose (see the table above and RESULTS.md).
- It has false positives (for example IFSC-shaped uppercase words, and numbers after `order number`).
- It does not stop prompt injection and does not inspect images, files or tool-call arguments.
- Restored output contains the real values; where you send it afterwards is up to you.
- Mappings live in memory only and are cleared after each request.

See [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) and [docs/DESIGN.md](docs/DESIGN.md).
**This reduces exposure; it is not a compliance guarantee.**

## Development

```
pip install -e ".[dev]"
ruff check . && mypy && pytest
```

All tests, fixtures and benchmark data use synthetic identifiers generated in this repo. Never put
real identifiers in issues, tests or docs. MIT licensed.
