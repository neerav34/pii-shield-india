"""Pure-ASGI middleware (no FastAPI/Starlette import; works with any ASGI app).

Redacts the JSON request body of matching POST paths, restores JSON and SSE responses.
SSE is restored line by line as it arrives, never buffered whole (docs/DECISIONS.md D7).
"""

import json
from collections.abc import Awaitable, Callable, Iterable, MutableMapping
from fnmatch import fnmatchcase
from typing import Any

from pii_shield.mapping import Mapping
from pii_shield.openai import SSERestorer, redact_chat_request, restore_chat_response
from pii_shield.shield import Shield

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


class _TooLarge(Exception):
    pass


def _header(headers: Iterable[tuple[bytes, bytes]], name: bytes) -> bytes:
    return next((v for k, v in headers if k.lower() == name), b"")


class PIIShieldMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        shield: Shield | None = None,
        paths: Iterable[str] = ("/v1/chat/completions",),
        max_body_bytes: int = 8 * 1024 * 1024,
        add_header: bool = True,
    ) -> None:
        self.app = app
        self.shield = shield or Shield()
        # Exact paths, or `*` patterns such as /openai/deployments/*/chat/completions
        self.paths = tuple(paths)
        self.max_body_bytes = max_body_bytes
        self.add_header = add_header

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST" or not self._matches(scope["path"]):
            await self.app(scope, receive, send)
            return
        try:
            raw = await self._read_body(receive)
        except _TooLarge:
            await self._reject(send)
            return
        if raw is None:  # client disconnected while sending
            return
        mapping = Mapping()
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = None
        try:
            if isinstance(payload, dict):
                redacted, mapping = redact_chat_request(payload, self.shield)
                raw = json.dumps(redacted, ensure_ascii=False).encode("utf-8")
                scope = {**scope, "headers": self._request_headers(scope["headers"], len(raw))}
            # A non-JSON body is forwarded unchanged: the upstream rejects it too, nothing to scan.
            sent = False

            async def replay() -> Message:
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type": "http.request", "body": raw, "more_body": False}
                return await receive()

            await self.app(scope, replay, _ResponseRestorer(send, mapping, self).send)
        finally:
            mapping.clear()

    def _matches(self, path: str) -> bool:
        return any(path == p or fnmatchcase(path, p) for p in self.paths)

    async def _read_body(self, receive: Receive) -> bytes | None:
        chunks: list[bytes] = []
        size = 0
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return None
            chunk = msg.get("body", b"")
            size += len(chunk)
            if size > self.max_body_bytes:
                raise _TooLarge
            chunks.append(chunk)
            if not msg.get("more_body"):
                return b"".join(chunks)

    @staticmethod
    def _request_headers(
        headers: Iterable[tuple[bytes, bytes]], length: int
    ) -> list[tuple[bytes, bytes]]:
        drop = {b"content-length", b"accept-encoding", b"transfer-encoding"}
        kept = [(k, v) for k, v in headers if k.lower() not in drop]
        # identity: a compressed response could not be restored
        return [*kept, (b"content-length", str(length).encode()), (b"accept-encoding", b"identity")]

    @staticmethod
    async def _reject(send: Send) -> None:
        body = b'{"error":"request body too large"}'
        headers = [(b"content-type", b"application/json"), (b"content-length", b"%d" % len(body))]
        await send({"type": "http.response.start", "status": 413, "headers": headers})
        await send({"type": "http.response.body", "body": body})


class _ResponseRestorer:
    def __init__(self, send: Send, mapping: Mapping, mw: PIIShieldMiddleware) -> None:
        self._send = send
        self._mapping = mapping
        self._mw = mw
        self._mode = "raw"
        self._start: Message | None = None
        self._json = bytearray()
        self._pending = b""
        self._sse: SSERestorer | None = None

    async def send(self, message: Message) -> None:
        if message["type"] == "http.response.start":
            await self._on_start(message)
        elif message["type"] == "http.response.body":
            await self._on_body(message)
        else:
            await self._send(message)

    async def _on_start(self, message: Message) -> None:
        headers = list(message.get("headers", []))
        ctype = _header(headers, b"content-type").lower()
        encoding = _header(headers, b"content-encoding").lower()
        if len(self._mapping) == 0 or encoding not in (b"", b"identity"):
            self._mode = "raw"
        elif ctype.startswith(b"text/event-stream"):
            self._mode = "sse"
            self._sse = SSERestorer(self._mapping, self._mw.shield)
            headers = [(k, v) for k, v in headers if k.lower() != b"content-length"]
        elif ctype.startswith(b"application/json"):
            self._mode = "json"
        if self._mw.add_header:  # count of distinct values redacted, never the values
            count = str(len(self._mapping)).encode()
            headers.append((b"x-pii-shield-redactions", count))
        message = {**message, "headers": headers}
        if self._mode == "json":
            self._start = message  # sent with the final Content-Length once the body is known
        else:
            await self._send(message)

    async def _on_body(self, message: Message) -> None:
        body = message.get("body", b"")
        more = bool(message.get("more_body"))
        if self._mode == "raw":
            await self._send(message)
        elif self._mode == "json":
            self._json += body
            if not more:
                await self._finish_json()
        else:
            await self._on_sse(body, more)

    async def _finish_json(self) -> None:
        assert self._start is not None
        out = bytes(self._json)
        try:
            obj = json.loads(out)
            if isinstance(obj, dict):
                restored = restore_chat_response(obj, self._mapping, self._mw.shield)
                out = json.dumps(restored, ensure_ascii=False).encode("utf-8")
        except ValueError:
            pass
        headers = [(k, v) for k, v in self._start["headers"] if k.lower() != b"content-length"]
        headers.append((b"content-length", str(len(out)).encode()))
        await self._send({**self._start, "headers": headers})
        await self._send({"type": "http.response.body", "body": out, "more_body": False})

    async def _on_sse(self, body: bytes, more: bool) -> None:
        assert self._sse is not None
        self._pending += body
        lines = self._pending.split(b"\n")
        self._pending = lines.pop()  # trailing partial line, if any
        out: list[bytes] = []
        for line in [*(x + b"\n" for x in lines), *([self._pending] if not more else [])]:
            try:
                text = line.decode("utf-8")
            except UnicodeDecodeError:
                out.append(line)  # not valid UTF-8: forward the exact bytes, never alter them
                continue
            out += (x.encode("utf-8") for x in self._sse.feed_line(text))
        if not more:
            self._pending = b""
            out += (x.encode("utf-8") for x in self._sse.finish())
        data = b"".join(out)
        if data or not more:
            await self._send({"type": "http.response.body", "body": data, "more_body": more})
