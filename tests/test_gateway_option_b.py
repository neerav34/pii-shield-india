"""The route from examples/gateway_integration.md (Option B) against a mocked upstream."""

import json

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.testclient import TestClient

from pii_shield import Shield
from pii_shield.openai import redact_chat_request, restore_chat_response, restore_sse_stream

PAN = "ABCPE1234F"  # synthetic
received = []


def upstream(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    received.append(request.content)
    if body.get("stream"):

        def ev(t, fin=None):
            d = {} if t is None else {"content": t}
            c = {
                "id": "u",
                "model": "m",
                "choices": [{"index": 0, "delta": d, "finish_reason": fin}],
            }
            return f"data: {json.dumps(c)}\n\n"

        data = ev("PAN [PA") + ev("N_1] ok") + ev(None, "stop") + "data: [DONE]\n\n"
        return httpx.Response(
            200, content=data.encode(), headers={"content-type": "text/event-stream"}
        )
    msg = {"role": "assistant", "content": "got [PAN_1]"}
    return httpx.Response(200, json={"choices": [{"index": 0, "message": msg}]})


shield = Shield()
client = httpx.AsyncClient(base_url="http://up", transport=httpx.MockTransport(upstream))
app = FastAPI()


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

    up = await client.send(
        client.build_request("POST", "/v1/chat/completions", json=body2), stream=True
    )

    async def lines():
        try:
            async for line in restore_sse_stream(up.aiter_lines(), mapping, shield):
                yield line + "\n"
        finally:
            mapping.clear()
            await up.aclose()

    return StreamingResponse(lines(), media_type="text/event-stream")


def body(stream):
    return {"stream": stream, "messages": [{"role": "user", "content": f"pan {PAN}"}]}


def test_json_route():
    r = TestClient(app).post("/v1/chat/completions", json=body(False))
    assert r.json()["choices"][0]["message"]["content"] == f"got {PAN}"
    assert PAN.encode() not in received[-1]


def test_stream_route_restores_split_token_and_keeps_event_framing():
    with TestClient(app).stream("POST", "/v1/chat/completions", json=body(True)) as r:
        raw = r.read().decode()
    assert PAN.encode() not in received[-1]
    text = "".join(
        json.loads(line[6:])["choices"][0]["delta"].get("content", "")
        for line in raw.splitlines()
        if line.startswith("data: {")
    )
    assert text == f"PAN {PAN} ok"
    assert raw.endswith("data: [DONE]\n\n")
