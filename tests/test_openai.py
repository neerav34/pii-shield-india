from pii_shield import Shield
from pii_shield.openai import redact_chat_request, restore_chat_response

PAN = "ABCPE1234F"  # synthetic
PHONE = "+91 98765 43210"


def test_request_redacts_str_and_text_parts_with_shared_mapping():
    s = Shield()
    body = {
        "model": "m",
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": "be brief"},
            {"role": "user", "content": f"my pan {PAN}"},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"call {PHONE} or {PAN}"},
                    {"type": "image_url", "image_url": {"url": f"http://x/{PAN}"}},
                ],
            },
            {"role": "assistant", "content": None},
        ],
    }
    out, mapping = redact_chat_request(body, s)
    assert out["messages"][1]["content"] == "my pan [PAN_1]"
    assert out["messages"][2]["content"][0]["text"] == "call [PHONE_1] or [PAN_1]"
    assert out["messages"][2]["content"][1]["image_url"]["url"] == f"http://x/{PAN}"
    assert out["messages"][3]["content"] is None and out["temperature"] == 0.2
    assert body["messages"][1]["content"] == f"my pan {PAN}"  # input not mutated
    assert len(mapping) == 2


def test_request_without_messages_is_untouched():
    out, mapping = redact_chat_request({"model": "m"}, Shield())
    assert out == {"model": "m"} and len(mapping) == 0


def test_history_numbering_is_stable_across_turns():
    s = Shield()
    turn1 = [{"role": "user", "content": f"pan {PAN}"}]
    turn2 = [
        *turn1,
        {"role": "assistant", "content": f"got {PAN}"},
        {"role": "user", "content": PHONE},
    ]
    t1, _ = redact_chat_request({"messages": turn1}, s)
    t2, _ = redact_chat_request({"messages": turn2}, s)
    assert t2["messages"][0] == t1["messages"][0]
    assert t2["messages"][1]["content"] == "got [PAN_1]"


def test_response_restore_content_and_refusal():
    s = Shield()
    _, mapping = redact_chat_request({"messages": [{"role": "user", "content": PAN}]}, s)
    resp = {
        "id": "x",
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": "Your [PAN_1] is ok"}},
            {
                "index": 1,
                "message": {"role": "assistant", "content": None, "refusal": "no [PAN_1]"},
            },
        ],
    }
    out = restore_chat_response(resp, mapping, s)
    assert out["choices"][0]["message"]["content"] == f"Your {PAN} is ok"
    assert out["choices"][1]["message"]["refusal"] == f"no {PAN}"
    assert resp["choices"][0]["message"]["content"] == "Your [PAN_1] is ok"


def test_response_restores_reasoning_fields():
    s = Shield()
    _, mapping = redact_chat_request({"messages": [{"role": "user", "content": PAN}]}, s)
    msg = {
        "role": "assistant",
        "content": "ok",
        "reasoning": "user gave [PAN_1]",
        "reasoning_content": "[PAN_1]!",
    }
    out = restore_chat_response({"choices": [{"index": 0, "message": msg}]}, mapping, s)
    got = out["choices"][0]["message"]
    assert got["reasoning"] == f"user gave {PAN}" and got["reasoning_content"] == f"{PAN}!"
