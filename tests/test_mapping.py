import pytest

from pii_shield.mapping import Mapping, build_token_regex

RAW = "ABCPE1234F"  # synthetic


def test_same_value_same_token_and_numbering_per_type():
    m = Mapping()
    assert m.token_for("PAN", RAW) == "[PAN_1]"
    assert m.token_for("PAN", RAW) == "[PAN_1]"
    assert m.token_for("PAN", "ABCPE1234G") == "[PAN_2]"
    assert m.token_for("PHONE", "9876543210") == "[PHONE_1]"
    assert m.lookup("[PAN_2]") == "ABCPE1234G"
    assert m.lookup("[PAN_9]") is None


def test_exact_surface_string_is_the_key():
    m = Mapping()
    assert m.token_for("PHONE", "+91 98765 43210") != m.token_for("PHONE", "9876543210")


def test_reserved_tokens_are_skipped():
    m = Mapping()
    assert m.token_for("PAN", RAW, reserved={"[PAN_1]", "[PAN_2]"}) == "[PAN_3]"


def test_repr_never_shows_values():
    m = Mapping()
    m.token_for("PAN", RAW)
    assert RAW not in repr(m) and RAW not in str(m)
    assert "tokens=1" in repr(m)


def test_clear():
    m = Mapping()
    m.token_for("PAN", RAW)
    m.clear()
    assert len(m) == 0 and m.lookup("[PAN_1]") is None
    assert m.token_for("PAN", RAW) == "[PAN_1]"


@pytest.mark.parametrize("bad", ["[PAN]", "{TYPE}{TYPE}{N}", "[{N}]", ""])
def test_format_validation(bad):
    with pytest.raises(ValueError):
        Mapping(bad)


def test_token_regex_default_and_custom():
    assert build_token_regex("[{TYPE}_{N}]").findall("a [PAN_1] b [X_22] [pan_1]") == [
        "[PAN_1]",
        "[X_22]",
    ]
    bare = build_token_regex("{TYPE}_{N}")
    assert bare.findall("PAN_1 sPAN_1 PAN_12x PAN_3") == ["PAN_1", "PAN_3"]
    assert build_token_regex("<<{TYPE}:{N}>>").findall("<<PAN:1>>") == ["<<PAN:1>>"]
