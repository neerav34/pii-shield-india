"""OpenAI-compatible chat completions helpers: request, JSON response and SSE stream."""

import copy
import json
from collections.abc import AsyncIterable, AsyncIterator
from typing import Any

from pii_shield.mapping import Mapping
from pii_shield.shield import Shield
from pii_shield.stream import StreamRestorer

# only these message/delta fields are rewritten; everything else is kept
_FIELDS = ("content", "refusal", "reasoning", "reasoning_content")


def redact_chat_request(body: dict[str, Any], shield: Shield) -> tuple[dict[str, Any], Mapping]:
    """Redact messages[].content (str, or list parts of type "text") with ONE shared mapping."""
    out = copy.deepcopy(body)
    slots: list[tuple[dict[str, Any], str]] = []
    messages = out.get("messages")
    for msg in messages if isinstance(messages, list) else []:
        if not isinstance(msg, dict):
            continue
        content = msg.get("content")
        if isinstance(content, str):
            slots.append((msg, "content"))
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    if isinstance(part.get("text"), str):
                        slots.append((part, "text"))
    batch = shield.redact_many([holder[key] for holder, key in slots])
    for (holder, key), text in zip(slots, batch.texts, strict=True):
        holder[key] = text
    return out, batch.mapping


def restore_chat_response(resp: dict[str, Any], mapping: Mapping, shield: Shield) -> dict[str, Any]:
    """Restore choices[].message.content (and refusal) of a non-streaming response."""
    out = copy.deepcopy(resp)
    choices = out.get("choices")
    for choice in choices if isinstance(choices, list) else []:
        msg = choice.get("message") if isinstance(choice, dict) else None
        if isinstance(msg, dict):
            for field in _FIELDS:
                if isinstance(msg.get(field), str):
                    msg[field] = shield.restore(msg[field], mapping)
    return out


def _dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


class SSERestorer:
    """Push-style SSE rewriter: one StreamRestorer per choice index (and delta field).

    Lines may carry their newline or not; blank separator lines pass through. When a choice
    finishes (or at [DONE] / end of upstream) held text is emitted in a synthetic chunk placed
    before the terminating event, keeping the original id, model and choice index.
    """

    def __init__(self, mapping: Mapping, shield: Shield) -> None:
        self._mapping = mapping
        self._shield = shield
        self._restorers: dict[tuple[int, str], StreamRestorer] = {}
        self._meta: dict[int, dict[str, Any]] = {}
        self._nl = "\n"

    def _restorer(self, idx: int, field: str) -> StreamRestorer:
        key = (idx, field)
        if key not in self._restorers:
            self._restorers[key] = self._shield.stream_restorer(self._mapping)
        return self._restorers[key]

    def _flush_choice(self, idx: int) -> dict[str, str]:
        out = {}
        for field in _FIELDS:
            r = self._restorers.pop((idx, field), None)
            if r is not None:
                out[field] = r.flush()
        return out

    def _synthetic(self, idx: int, field: str, text: str, nl: str) -> list[str]:
        chunk = dict(self._meta.get(idx, {}))
        chunk["choices"] = [{"index": idx, "delta": {field: text}, "finish_reason": None}]
        return [f"data: {_dumps(chunk)}{nl}", nl]

    def _flush_all(self, nl: str) -> list[str]:
        lines: list[str] = []
        for idx in sorted({i for i, _ in self._restorers}):
            for field, text in self._flush_choice(idx).items():
                if text:
                    lines += self._synthetic(idx, field, text, nl)
        return lines

    def feed_line(self, line: str) -> list[str]:
        body = line.rstrip("\r\n")
        nl = line[len(body) :]
        self._nl = nl  # follow the stream's own line ending (none if lines are pre-stripped)
        if not body.startswith("data:"):
            return [line]
        payload = body[5:].lstrip(" ")
        if payload == "[DONE]":
            return [*self._flush_all(self._nl), line]
        try:
            obj = json.loads(payload)
        except ValueError:
            return [line]
        if not isinstance(obj, dict) or not isinstance(obj.get("choices"), list):
            return [line]
        extra: list[str] = []
        for choice in obj["choices"]:
            if not isinstance(choice, dict):
                continue
            idx = choice.get("index", 0)
            if not isinstance(idx, int):
                continue
            self._meta[idx] = {
                k: obj[k]
                for k in ("id", "object", "created", "model", "system_fingerprint")
                if k in obj
            }
            delta = choice.get("delta")
            if isinstance(delta, dict):
                for field in _FIELDS:
                    if isinstance(delta.get(field), str):
                        delta[field] = self._restorer(idx, field).feed(delta[field])
            if choice.get("finish_reason") is not None:
                for field, text in self._flush_choice(idx).items():
                    if not text:
                        continue
                    if isinstance(delta, dict) and isinstance(delta.get(field), str):
                        delta[field] += text  # this chunk already carries text: keep order
                    else:
                        extra += self._synthetic(idx, field, text, nl)
        return [*extra, f"data: {_dumps(obj)}{nl}"]

    def finish(self) -> list[str]:
        """Upstream ended without [DONE]: release anything still held."""
        return self._flush_all(self._nl)


async def restore_sse_stream(
    upstream_lines: AsyncIterable[str | bytes], mapping: Mapping, shield: Shield
) -> AsyncIterator[str | bytes]:
    """Restore an OpenAI SSE stream line by line; yields the same type it received."""
    rest = SSERestorer(mapping, shield)
    as_bytes = False
    async for line in upstream_lines:
        as_bytes = isinstance(line, bytes)
        text = line.decode("utf-8") if isinstance(line, bytes) else line
        for out in rest.feed_line(text):
            yield out.encode("utf-8") if as_bytes else out
    for out in rest.finish():
        yield out.encode("utf-8") if as_bytes else out
