from hypothesis import given
from hypothesis import strategies as st

from pii_shield import Shield
from tests.helpers import make_aadhaar

DEVANAGARI = str.maketrans("0123456789", "०१२३४५६७८९")
ARABIC_INDIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
FULLWIDTH = str.maketrans("0123456789", "０１２３４５６７８９")
AAD = make_aadhaar("29876543210")
SCRIPTS = [DEVANAGARI, ARABIC_INDIC, FULLWIDTH]


def test_aadhaar_in_other_digit_scripts_is_redacted_and_restored_exactly():
    s = Shield()
    for tr in SCRIPTS:
        for v in (AAD, f"{AAD[:4]} {AAD[4:8]} {AAD[8:]}"):
            raw = v.translate(tr)
            r = s.redact(f"Aadhaar {raw} ok")
            assert r.text == "Aadhaar [AADHAAR_1] ok"
            assert s.restore(r.text, r.mapping) == f"Aadhaar {raw} ok"  # original digits back


def test_phone_in_other_digit_scripts():
    s = Shield()
    for tr in SCRIPTS:
        raw = "+91 98765 43210".translate(tr)
        r = s.redact(f"call {raw} now")
        assert r.text == "call [PHONE_1] now"
        assert s.restore(r.text, r.mapping) == f"call {raw} now"


def test_offsets_refer_to_the_original_text_even_with_other_characters_around():
    s = Shield()
    raw = AAD.translate(DEVANAGARI)
    text = f"नमस्ते 😀 आधार {raw} धन्यवाद"
    r = s.redact(text)
    f = r.findings[0]
    assert text[f.start : f.end] == raw and f.type == "AADHAAR"


def test_mixed_ascii_and_other_digits_in_one_number():
    s = Shield()
    raw = AAD[:6] + AAD[6:].translate(DEVANAGARI)
    assert s.redact(raw).text == "[AADHAAR_1]"


def test_bad_checksum_in_other_scripts_is_still_rejected():
    bad = AAD[:-1] + str((int(AAD[-1]) + 1) % 10)
    assert Shield().redact(bad.translate(DEVANAGARI)).findings == []


def test_ascii_text_is_unchanged_fast_path():
    s = Shield()
    assert s.redact(f"PAN ABCPE1234F and {AAD}").text == "PAN [PAN_1] and [AADHAAR_1]"


def test_superscripts_and_non_decimal_digits_are_left_alone():
    # '²' and '①' are digits but not decimal digits; they must not crash or be rewritten
    assert Shield().redact("x² ①②③ y").text == "x² ①②③ y"


@given(st.text(alphabet="0123456789०१२३४५६७८९٠١٢٣٤٥٦٧٨٩ -+abc@.", max_size=40))
def test_round_trip_and_valid_spans_with_mixed_digit_scripts(text):
    s = Shield()
    r = s.redact(text)
    assert s.restore(r.text, r.mapping) == text
    for f in r.findings:
        assert 0 <= f.start < f.end <= len(text)
