import re
from collections import Counter

from bench.generate import generate

from pii_shield.detectors.verhoeff import verhoeff_valid

SEED = 4321
AADHAAR_SHAPE = re.compile(
    r"(?<!\d)(?<!\d{4}[ -])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?!\d)(?![ -]\d{4}(?!\d))"
)


def test_deterministic_for_a_seed_and_different_across_seeds():
    a = [(i.text, i.gold) for i in generate(300, SEED)]
    assert a == [(i.text, i.gold) for i in generate(300, SEED)]
    assert a != [(i.text, i.gold) for i in generate(300, SEED + 1)]


def test_gold_spans_are_well_formed_per_type():
    items = generate(1500, SEED)
    seen = Counter()
    for it in items:
        for typ, s, e in it.gold:
            v = it.text[s:e]
            seen[typ] += 1
            if typ == "AADHAAR":
                d = re.sub(r"[ -]", "", v)
                assert len(d) == 12 and d[0] in "23456789" and verhoeff_valid(d)
            elif typ == "PAN":
                assert re.fullmatch(r"[A-Za-z]{3}[PCHFATBLJGpchfatbljg][A-Za-z]\d{4}[A-Za-z]", v)
            elif typ == "PHONE":
                assert re.fullmatch(r"(?:\+91|91|0)?[ -]?[6-9]\d{4}[ -]?\d{5}", v)
            elif typ == "UPI":
                assert "@" in v and "." not in v.split("@")[1]
            elif typ == "IFSC":
                assert re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", v)
            elif typ == "EMAIL":
                assert re.fullmatch(r"[\w.+-]+@[\w.-]+\.[a-z]+", v)
    assert set(seen) == {"AADHAAR", "PAN", "PHONE", "UPI", "IFSC", "EMAIL"}


def test_kinds_present_and_negatives_have_no_gold():
    items = generate(1500, SEED)
    kinds = Counter(i.kind for i in items)
    assert set(kinds) == {"positive", "design_limit", "hard_negative", "plain"}
    assert all(not i.gold for i in items if i.kind in ("hard_negative", "plain"))


def test_aadhaar_like_negatives_really_fail_the_checksum():
    # card numbers are excluded by the same adjacency rule the detector uses
    for it in generate(1500, SEED):
        if it.kind == "hard_negative":
            for m in re.finditer(
                r"(?<!\d)(?<!\d{4}[ -])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?!\d)(?![ -]\d{4}(?!\d))",
                it.text,
            ):
                d = re.sub(r"[ -]", "", m.group())
                assert not verhoeff_valid(d)
