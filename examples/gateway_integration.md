# Using pii-shield in an OpenAI-compatible FastAPI gateway

Synthetic values only. Try the before/after demo first: `python examples/fastapi_demo.py`
(`PII_SHIELD=off` shows the unprotected flow).

## Option A: middleware (least code)

```python
import os
from pii_shield import Shield
from pii_shield.middleware import PIIShieldMiddleware

# ... after your other middleware and routes are registered:
if os.environ.get("PII_SHIELD", "off").lower() == "on":
    app.add_middleware(PIIShieldMiddleware, shield=Shield(), paths=["/v1/chat/completions"])
```

Suggested flag: `PII_SHIELD=on|off` (default off until you have checked it on your traffic).

**Order matters.** In Starlette/FastAPI the middleware added *last* is the outermost, so it sees the
request first. Add the shield **after** your logging, tracing, caching and auth middleware if you
want those to see only redacted bodies. Anything outside the shield (a reverse proxy, an access log
that records bodies, an APM agent) still sees raw prompts.

`paths` takes exact paths or `*` patterns, e.g. `/openai/deployments/*/chat/completions`. They are
compared with the full request path, so if the gateway is mounted under a prefix, include it.

What it does for the matching POST paths:

- redacts `messages[].content` (string or `{"type": "text"}` parts) with one shared mapping;
- restores JSON responses, and restores SSE responses line by line without buffering the stream;
- sets `Content-Length` and `Accept-Encoding: identity` on the request it forwards;
- adds `x-pii-shield-redactions: <n>` (distinct values redacted, never the values);
- clears the mapping in a `finally` block; a request body over 8 MiB gets a 413.

## Option B: call the helpers inside your route

Use this when the gateway already makes the upstream call itself and you want full control.

```python
import httpx
from fastapi import Request
from fastapi.responses import JSONResponse, StreamingResponse
from pii_shield import Shield
from pii_shield.openai import redact_chat_request, restore_chat_response, restore_sse_stream

shield = Shield()
client = httpx.AsyncClient(base_url=UPSTREAM_URL)


@app.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json()
    body2, mapping = redact_chat_request(body, shield)
    if not body.get("stream"):
        try:
            resp = (await client.post("/v1/chat/completions", json=body2)).json()
            return JSONResponse(restore_chat_response(resp, mapping, shield))
        finally:
            mapping.clear()

    upstream = await client.send(
        client.build_request("POST", "/v1/chat/completions", json=body2), stream=True
    )

    async def lines():
        try:
            async for line in restore_sse_stream(upstream.aiter_lines(), mapping, shield):
                yield line + "\n"  # aiter_lines() strips newlines; blank lines separate events
        finally:
            mapping.clear()
            await upstream.aclose()

    return StreamingResponse(lines(), media_type="text/event-stream")
```

`restore_sse_stream` accepts `str` or `bytes` lines and yields the same type. If the lines still carry
their `\n` (for example `aiter_bytes()` split on newlines), yield them as they are.

## Conversation history

Clients resend the whole history each turn. The whole `messages` array is redacted in one pass with
one mapping, numbering follows order of first appearance, and the same value always gets the same
token. So an unchanged history produces the same tokens on every turn, and a value in an earlier
assistant message (which your client holds in restored form) is re-redacted to the same token.
The mapping itself is rebuilt on every request and never stored.

If a client truncates old messages, numbers can shift between turns. That is harmless, because each
request is restored with its own mapping.

## Metrics

`shield.counters` holds plain numbers only (never values):

```python
shield.counters.redactions  # Counter by type, e.g. {"PAN": 12, "PHONE": 7}
shield.counters.unrestored_altered  # model returned a token without its delimiters
shield.counters.unrestored_unknown  # model invented a token-shaped string
shield.counters.restore_calls, shield.counters.restore_seconds
```

They are not thread-safe; read them from the same event loop that serves requests, or wrap them.
For an alert per response, pass `ShieldConfig(on_unrestored_token="callback", unrestored_callback=fn)`.

## Caches in front of the model

A cache that sits **inside** the shield stores redacted prompts and answers that contain tokens, and
each caller's own mapping restores them. Two different people therefore share cache keys such as
`[PAN_1]`. That is fine for answers that do not depend on the value, and wrong for answers that do
(for example "is this PAN valid?"). Decide per route whether to cache.

## Not covered in v1

Tool/function-call arguments, `name` and metadata fields, images and files, names and addresses.
See `docs/THREAT_MODEL.md`. This reduces exposure; it is not a compliance guarantee.
