"""Before/after demo: what the upstream LLM receives vs what the client gets back.

Synthetic data only. Needs the fastapi extra:  pip install "pii-shield-india[fastapi]"
Run:  python examples/fastapi_demo.py        (PII_SHIELD=off shows the unprotected flow)
"""

import json
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.testclient import TestClient

from pii_shield import Shield
from pii_shield.detectors.verhoeff import verhoeff_check_digit
from pii_shield.middleware import PIIShieldMiddleware

AADHAAR = "29876543210" + verhoeff_check_digit("29876543210")  # synthetic, checksum-valid
PROMPT = f"My PAN is ABCPE1234F, mobile +91 98765 43210, Aadhaar {AADHAAR}. Are these valid?"
seen: dict[str, str] = {}  # what the fake upstream received


def sse(text: str | None, finish: str | None = None) -> bytes:
    delta = {} if text is None else {"content": text}
    chunk = {
        "id": "demo",
        "object": "chat.completion.chunk",
        "model": "fake-llm",
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
    }
    return f"data: {json.dumps(chunk)}\n\n".encode()


def build_app(shield_on: bool) -> FastAPI:
    app = FastAPI()

    @app.post("/v1/chat/completions")
    async def chat(request: Request):  # stands in for the real LLM provider
        body = await request.json()
        prompt = body["messages"][-1]["content"]
        seen["prompt"] = prompt
        # A model that refers to the identifiers by whatever it was given:
        words = prompt.replace(",", "").replace(".", "").split()
        pan = next(w for w in words if "PAN_" in w or w.startswith("ABCPE"))
        if body.get("stream"):

            def gen():
                yield sse("The PAN you gave me, " + pan[: len(pan) // 2])  # token split mid-way
                yield sse(pan[len(pan) // 2 :] + ", looks valid.")
                yield sse(None, "stop")
                yield b"data: [DONE]\n\n"

            return StreamingResponse(gen(), media_type="text/event-stream")
        msg = {"role": "assistant", "content": f"The PAN you gave me, {pan}, looks valid."}
        return JSONResponse({"id": "demo", "choices": [{"index": 0, "message": msg}]})

    if shield_on:
        app.add_middleware(PIIShieldMiddleware, shield=Shield(), paths=["/v1/chat/completions"])
    return app


def main() -> None:
    on = os.environ.get("PII_SHIELD", "on").lower() == "on"
    client = TestClient(build_app(on))
    body = {"model": "fake-llm", "messages": [{"role": "user", "content": PROMPT}]}
    print(f"PII_SHIELD={'on' if on else 'off'}\n")
    print("1. client sends:        ", PROMPT)

    r = client.post("/v1/chat/completions", json=body)
    print("2. upstream receives:   ", seen["prompt"])
    print("3. client gets (JSON):  ", r.json()["choices"][0]["message"]["content"])
    print("   redactions header:   ", r.headers.get("x-pii-shield-redactions"))

    text = ""
    with client.stream("POST", "/v1/chat/completions", json={**body, "stream": True}) as s:
        for line in s.iter_lines():
            if line.startswith("data: {"):
                text += json.loads(line[6:])["choices"][0]["delta"].get("content", "")
    print("4. client gets (stream):", text)


if __name__ == "__main__":
    main()
