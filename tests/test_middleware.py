import asyncio
import gzip
import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.testclient import TestClient

from pii_shield import Shield
from pii_shield.middleware import PIIShieldMiddleware

PAN = "ABCPE1234F"  # synthetic
PHONE = "+91 98765 43210"
META = {"id": "c1", "object": "chat.completion.chunk", "created": 1, "model": "m"}


def sse(content, finish=None):
    delta = {} if content is None else {"content": content}
    ch = {"index": 0, "delta": delta, "finish_reason": finish}
    return f"data: {json.dumps({**META, 'choices': [ch]})}\n\n".encode()


class CapturingShield(Shield):
    def __init__(self):
        super().__init__()
        self.mappings = []

    def redact_many(self, texts):
        b = super().redact_many(texts)
        self.mappings.append(b.mapping)
        return b


def build(shield=None, **kw):
    seen = {}
    app = FastAPI()

    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        raw = await request.body()
        seen["raw"] = raw
        seen["headers"] = dict(request.headers)
        body = json.loads(raw)
        if body.get("stream"):

            async def gen():
                yield sse("Your PAN is [PA")
                yield sse("N_1] and phone [PHONE")
                yield sse("_1]. bye [")
                yield sse(None, "stop")
                yield b"data: [DONE]\n\n"

            return StreamingResponse(gen(), media_type="text/event-stream")
        msg = {"role": "assistant", "content": "Checked [PAN_1] and [PHONE_1]."}
        return JSONResponse({"id": "x", "choices": [{"index": 0, "message": msg}]})

    @app.post("/other")
    async def other(request: Request):
        seen["other"] = await request.body()
        return Response("[PAN_1]", media_type="text/plain")

    app.add_middleware(PIIShieldMiddleware, shield=shield or Shield(), **kw)
    return app, seen


def req(stream=False):
    return {
        "model": "m",
        "stream": stream,
        "messages": [{"role": "user", "content": f"pan {PAN}, call {PHONE}"}],
    }


def test_json_upstream_never_sees_raw_client_gets_restored():
    shield = CapturingShield()
    app, seen = build(shield)
    r = TestClient(app).post("/v1/chat/completions", json=req())
    assert PAN.encode() not in seen["raw"] and b"98765" not in seen["raw"]
    assert b"[PAN_1]" in seen["raw"] and b"[PHONE_1]" in seen["raw"]
    assert r.json()["choices"][0]["message"]["content"] == f"Checked {PAN} and {PHONE}."
    assert r.headers["x-pii-shield-redactions"] == "2"
    assert int(r.headers["content-length"]) == len(r.content)
    assert int(seen["headers"]["content-length"]) == len(seen["raw"])
    assert seen["headers"]["accept-encoding"] == "identity"
    assert [len(m) for m in shield.mappings] == [0]  # cleared after the request


def test_sse_upstream_never_sees_raw_client_gets_restored():
    app, seen = build()
    with TestClient(app).stream("POST", "/v1/chat/completions", json=req(True)) as r:
        lines = list(r.iter_lines())
    assert PAN.encode() not in seen["raw"]
    text = ""
    for line in lines:
        if line.startswith("data: {"):
            for c in json.loads(line[6:])["choices"]:
                text += c["delta"].get("content", "")
    assert text == f"Your PAN is {PAN} and phone {PHONE}. bye ["
    assert lines[-2] == "data: [DONE]"
    assert "content-length" not in r.headers
    assert r.headers["x-pii-shield-redactions"] == "2"


def test_other_paths_methods_and_bad_bodies_untouched():
    app, seen = build()
    c = TestClient(app, raise_server_exceptions=False)
    assert c.post("/other", content=PAN).text == "[PAN_1]" and seen["other"] == PAN.encode()
    assert c.get("/v1/chat/completions").status_code == 405
    r = c.post("/v1/chat/completions", content=b"not json")
    assert seen["raw"] == b"not json" and r.status_code == 500  # fake upstream rejects it


def test_request_without_pii_passes_unchanged_with_zero_header():
    app, seen = build()
    body = {"messages": [{"role": "user", "content": "hello"}]}
    r = TestClient(app).post("/v1/chat/completions", json=body)
    assert json.loads(seen["raw"]) == body
    assert r.headers["x-pii-shield-redactions"] == "0"


def test_header_can_be_disabled_and_oversize_is_rejected():
    app, _ = build(add_header=False, max_body_bytes=50)
    c = TestClient(app)
    r = c.post("/v1/chat/completions", json=req())
    assert r.status_code == 413 and "x-pii-shield-redactions" not in r.headers
    app, _ = build(add_header=False)
    assert (
        "x-pii-shield-redactions"
        not in TestClient(app).post("/v1/chat/completions", json=req()).headers
    )


def test_compressed_upstream_response_is_passed_through_untouched():
    app = FastAPI()
    payload = gzip.compress(b'{"choices":[{"message":{"content":"[PAN_1]"}}]}')

    @app.post("/v1/chat/completions")
    async def chat():
        return Response(
            payload, media_type="application/json", headers={"content-encoding": "gzip"}
        )

    app.add_middleware(PIIShieldMiddleware, shield=Shield())
    r = TestClient(app).post("/v1/chat/completions", json=req())
    assert r.content == b'{"choices":[{"message":{"content":"[PAN_1]"}}]}'  # httpx decoded gzip


def test_sse_is_not_buffered_and_mapping_cleared():
    shield = CapturingShield()

    async def run():
        release = asyncio.Event()
        out = []

        async def app(scope, receive, send):
            await receive()
            await send(
                {
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [(b"content-type", b"text/event-stream")],
                }
            )
            await send({"type": "http.response.body", "body": sse("hi [PA"), "more_body": True})
            # a buffering middleware would never emit the first event, so this wait times out
            await asyncio.wait_for(release.wait(), 2)
            await send({"type": "http.response.body", "body": sse("N_1] end"), "more_body": False})

        async def send(msg):
            out.append(msg)
            if msg["type"] == "http.response.body" and msg["body"]:
                release.set()

        body = json.dumps(req(True)).encode()
        sent = False

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            await asyncio.sleep(10)
            return {"type": "http.disconnect"}

        mw = PIIShieldMiddleware(app, shield=shield)
        scope = {"type": "http", "method": "POST", "path": "/v1/chat/completions", "headers": []}
        await mw(scope, receive, send)
        return out

    out = asyncio.run(run())
    bodies = b"".join(m["body"] for m in out if m["type"] == "http.response.body").decode()
    text = ""
    for line in bodies.splitlines():
        if line.startswith("data: {"):
            for c in json.loads(line[6:])["choices"]:
                text += c["delta"].get("content", "")
    assert text == f"hi {PAN} end"
    assert len(shield.mappings[0]) == 0


def test_sse_line_with_invalid_utf8_is_forwarded_byte_identical():
    bad = b'data: {"choices":[{"index":0,"delta":{"content":"\xff\xfe [PAN_1]"}}]}\n\n'
    good = sse("ok [PAN_1]")

    async def run():
        out = []

        async def app(scope, receive, send):
            await receive()
            headers = [(b"content-type", b"text/event-stream")]
            await send({"type": "http.response.start", "status": 200, "headers": headers})
            await send({"type": "http.response.body", "body": bad + good, "more_body": False})

        async def send(msg):
            out.append(msg)

        body = json.dumps(req(True)).encode()
        sent = False

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return {"type": "http.disconnect"}

        scope = {"type": "http", "method": "POST", "path": "/v1/chat/completions", "headers": []}
        await PIIShieldMiddleware(app, shield=Shield())(scope, receive, send)
        return b"".join(m.get("body", b"") for m in out if m["type"] == "http.response.body")

    got = asyncio.run(run())
    assert got.startswith(bad)  # untouched, no U+FFFD substitution
    assert PAN.encode() in got and b"ok [PAN_1]" not in got  # the valid line is still restored


def test_paths_accept_glob_patterns_and_still_match_exactly():
    shield = CapturingShield()
    app = FastAPI()
    seen = {}

    @app.post("/openai/deployments/{name}/chat/completions")
    async def azure(name: str, request: Request):
        seen["raw"] = await request.body()
        return JSONResponse({"choices": [{"index": 0, "message": {"content": "ok [PAN_1]"}}]})

    @app.post("/not/covered")
    async def other(request: Request):
        seen["other"] = await request.body()
        return JSONResponse({"choices": [{"index": 0, "message": {"content": "ok [PAN_1]"}}]})

    app.add_middleware(
        PIIShieldMiddleware, shield=shield, paths=["/openai/deployments/*/chat/completions"]
    )
    c = TestClient(app)
    r = c.post("/openai/deployments/gpt-x/chat/completions", json=req())
    assert PAN.encode() not in seen["raw"]
    assert r.json()["choices"][0]["message"]["content"] == f"ok {PAN}"
    r2 = c.post("/not/covered", json=req())
    assert PAN.encode() in seen["other"] and "[PAN_1]" in r2.text  # untouched path
