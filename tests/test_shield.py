import pytest

from pii_shield import RestoreStats, Shield, ShieldConfig
from tests.helpers import make_aadhaar

PAN = "ABCPE1234F"  # synthetic
PHONE = "+91 98765 43210"


def test_spec_example():
    s = Shield()
    r = s.redact(f"My PAN is {PAN} and mobile {PHONE}")
    assert r.text == "My PAN is [PAN_1] and mobile [PHONE_1]"
    assert s.restore("Verified [PAN_1].", r.mapping) == f"Verified {PAN}."
    assert [(f.type, f.token) for f in r.findings] == [("PAN", "[PAN_1]"), ("PHONE", "[PHONE_1]")]


def test_same_value_twice_same_token():
    r = Shield().redact(f"{PAN} and again {PAN}")
    assert r.text == "[PAN_1] and again [PAN_1]"


def test_redact_many_shares_mapping_and_numbers_in_order():
    s = Shield()
    other = "ABCPE1234G"
    b = s.redact_many([f"a {PAN}", f"b {other}", f"c {PAN}"])
    assert b.texts == ["a [PAN_1]", "b [PAN_2]", "c [PAN_1]"]
    assert [f.source_index for f in b.findings] == [0, 1, 2]


def test_aadhaar_email_upi_ifsc_together():
    aad = make_aadhaar("29876543210")
    text = f"id {aad}, mail a.b@example.com, pay x1@okaxis, bank HDFC0001234"
    r = Shield().redact(text)
    assert r.text == "id [AADHAAR_1], mail [EMAIL_1], pay [UPI_1], bank [IFSC_1]"


def test_enclosing_match_wins_pan_inside_email():
    r = Shield().redact(f"{PAN}@example.com")
    assert r.text == "[EMAIL_1]"


def test_literal_token_in_input_is_not_rewritten():
    s = Shield()
    r = s.redact(f"see [PAN_1] but {PAN}")
    assert r.text == "see [PAN_1] but [PAN_2]"
    assert s.restore(r.text, r.mapping) == f"see [PAN_1] but {PAN}"


def test_unknown_lookalike_untouched_and_counted():
    s = Shield()
    r = s.redact(PAN)
    out, st = s.restore_with_stats("[PAN_1] [PAN_9] [link]", r.mapping)
    assert out == f"{PAN} [PAN_9] [link]"
    assert st == RestoreStats(restored=1, unknown=1, altered=0, dropped=0)


def test_altered_and_dropped():
    s = Shield()
    r = s.redact(f"{PAN} {PHONE}")
    _, st = s.restore_with_stats("your PAN_1 looks fine", r.mapping)
    assert (st.altered, st.dropped, st.restored) == (1, 1, 0)


def test_restored_value_is_not_rescanned():
    s = Shield()
    r = s.redact(f"{PAN}")
    r.mapping._tok2val["[PAN_1]"] = "[PAN_1]"  # value that looks like its own token
    assert s.restore("[PAN_1]", r.mapping) == "[PAN_1]"


def test_enabled_types_and_config_validation():
    r = Shield(ShieldConfig(enabled_types=frozenset({"PAN"}))).redact(f"{PAN} a@b.com")
    assert r.text == "[PAN_1] a@b.com"
    with pytest.raises(ValueError):
        ShieldConfig(enabled_types=frozenset({"NOPE"}))
    with pytest.raises(ValueError):
        ShieldConfig(on_unrestored_token="callback")


def test_callback_fires_only_for_altered_or_unknown():
    calls = []
    s = Shield(ShieldConfig(on_unrestored_token="callback", unrestored_callback=calls.append))
    r = s.redact(PAN)
    s.restore("[PAN_1]", r.mapping)
    s.restore("nothing", r.mapping)  # dropped only: informational
    assert calls == []
    s.restore("PAN_1 [PAN_5]", r.mapping)
    assert len(calls) == 1 and calls[0].altered == 1 and calls[0].unknown == 1


def test_custom_format_round_trip():
    s = Shield(ShieldConfig(token_format="<<{TYPE}:{N}>>"))
    r = s.redact(f"x {PAN} y")
    assert r.text == "x <<PAN:1>> y"
    assert s.restore(r.text, r.mapping) == f"x {PAN} y"


def test_counters():
    s = Shield()
    r = s.redact(f"{PAN} {PHONE}")
    s.restore("[PAN_1]", r.mapping)
    assert s.counters.redactions == {"PAN": 1, "PHONE": 1}
    assert s.counters.restore_calls == 1


def test_phone_with_prefix_and_context_beats_aadhaar():
    n = make_aadhaar("91987654321")  # 12 digits starting 91, valid Verhoeff
    assert Shield().redact(f"mobile {n}").text == "mobile [PHONE_1]"
    assert Shield().redact(f"ref {n}").text == "ref [AADHAAR_1]"


def test_invalid_on_unrestored_token_rejected():
    with pytest.raises(ValueError):
        ShieldConfig(on_unrestored_token="explode")  # type: ignore[arg-type]
