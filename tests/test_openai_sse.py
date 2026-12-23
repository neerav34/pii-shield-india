import asyncio
import json

from pii_shield import Shield
from pii_shield.openai import SSERestorer, redact_chat_request, restore_sse_stream

PAN = "ABCPE1234F"  # synthetic
PHONE = "+91 98765 43210"
META = {"id": "chatcmpl-1", "object": "chat.completion.chunk", "created": 1, "model": "m"}


def ev(*choices):
    return f"data: {json.dumps({**META, 'choices': list(choices)}, separators=(',', ':'))}"


def ch(i, content=None, finish=None, role=None):
    delta = {}
    if role:
        delta["role"] = role
    if content is not None:
        delta["content"] = content
    return {"index": i, "delta": delta, "finish_reason": finish}


def transcript():
    return [
        ev(ch(0, "", role="assistant"), ch(1, "", role="assistant")),
        "",
        ": keep-alive comment",
        ev(ch(0, "Your PAN is [PA"), ch(1, "Phone [PHO")),
        "",
        ev(ch(0, "N_1]. ok"), ch(1, "NE_1] and [lone [")),
        "",
        ev(ch(0, finish="stop"), ch(1, finish="stop")),
        "",
        "data: [DONE]",
        "",
    ]


def mapping_and_shield():
    s = Shield()
    _, m = redact_chat_request({"messages": [{"role": "user", "content": f"{PAN} {PHONE}"}]}, s)
    return s, m


def run(lines, s, m):
    async def src():
        for line in lines:
            yield line

    async def go():
        return [x async for x in restore_sse_stream(src(), m, s)]

    return asyncio.run(go())


def test_exact_transcript_two_choices_token_split_across_events():
    s, m = mapping_and_shield()
    got = run(transcript(), s, m)
    assert got == [
        ev(ch(0, "", role="assistant"), ch(1, "", role="assistant")),
        "",
        ": keep-alive comment",
        ev(ch(0, "Your PAN is "), ch(1, "Phone ")),
        "",
        ev(ch(0, f"{PAN}. ok"), ch(1, f"{PHONE} and [lone ")),
        "",
        # choice 1 still held a lone "[": released in a synthetic chunk before the finish event
        ev(ch(1, "[")),
        "",
        ev(ch(0, finish="stop"), ch(1, finish="stop")),
        "",
        "data: [DONE]",
        "",
    ]


def test_per_choice_text_equals_non_streaming_restore():
    s, m = mapping_and_shield()
    got = run(transcript(), s, m)
    text = {0: "", 1: ""}
    for line in got:
        if line.startswith("data: {"):
            for c in json.loads(line[6:])["choices"]:
                text[c["index"]] += c["delta"].get("content", "")
    assert text[0] == s.restore("Your PAN is [PAN_1]. ok", m)
    assert text[1] == s.restore("Phone [PHONE_1] and [lone [", m)


def test_bytes_in_bytes_out_and_newline_terminated_lines():
    s, m = mapping_and_shield()
    raw = [(line + "\n").encode() for line in transcript()]
    got = run(raw, s, m)
    assert all(isinstance(x, bytes) for x in got)
    assert b"[PAN_1]" not in b"".join(got) and PAN.encode() in b"".join(got)
    assert got[-2] == b"data: [DONE]\n"


def test_flushes_before_done_when_no_finish_reason():
    s, m = mapping_and_shield()
    lines = [ev(ch(0, "tail [")), "", "data: [DONE]", ""]
    got = run(lines, s, m)
    assert got == [ev(ch(0, "tail ")), "", ev(ch(0, "[")), "", "data: [DONE]", ""]


def test_flushes_when_upstream_ends_without_done():
    s, m = mapping_and_shield()
    got = run([ev(ch(0, "x [PA"))], s, m)
    assert got == [ev(ch(0, "x ")), ev(ch(0, "[PA")), ""]


def test_finish_chunk_carrying_text_keeps_order():
    s, m = mapping_and_shield()
    got = run([ev(ch(0, "a [PAN_")), ev(ch(0, "1] [", finish="stop"))], s, m)
    last = json.loads(got[-1][6:])
    assert last["choices"][0]["delta"]["content"] == f"{PAN} ["


def test_non_json_and_non_choice_events_pass_through():
    s, m = mapping_and_shield()
    lines = ["data: not json", 'data: {"usage":{"total_tokens":3}}', "event: ping", ""]
    assert run(lines, s, m) == lines


def test_refusal_is_restored_and_other_fields_kept():
    s, m = mapping_and_shield()
    e = {**META, "choices": [{"index": 0, "delta": {"refusal": "no [PAN_1]", "x": 1}}]}
    out = SSERestorer(m, s).feed_line("data: " + json.dumps(e))
    d = json.loads(out[-1][6:])["choices"][0]["delta"]
    assert d == {"refusal": f"no {PAN}", "x": 1}


def test_stream_restores_reasoning_delta_split_across_events():
    s, m = mapping_and_shield()
    pieces = ["see [PA", "N_1] now"]
    lines = [ev({"index": 0, "delta": {"reasoning": p}, "finish_reason": None}) for p in pieces] + [
        ev(ch(0, finish="stop")),
        "data: [DONE]",
    ]
    out = run(lines, s, m)
    text = "".join(
        json.loads(x[5:])["choices"][0]["delta"].get("reasoning", "")
        for x in out
        if x.startswith("data: {")
    )
    assert text == f"see {PAN} now"
