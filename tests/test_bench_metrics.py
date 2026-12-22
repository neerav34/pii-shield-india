from bench.baseline_regex import find
from bench.metrics import count, evaluate, prf

from pii_shield.detectors.verhoeff import verhoeff_check_digit


def test_exact_vs_overlap_scoring():
    gold = [("PAN", 0, 10)]
    near = [("PAN", 0, 9)]
    assert dict(count(gold, near, "exact", {"PAN"})) == {"PAN": [0, 1, 1]}
    assert dict(count(gold, near, "overlap", {"PAN"})) == {"PAN": [1, 0, 0]}
    assert dict(count(gold, [("EMAIL", 0, 10)], "overlap", {"PAN", "EMAIL"})) == {
        "EMAIL": [0, 1, 0],
        "PAN": [0, 0, 1],
    }


def test_one_to_one_matching_and_type_filter():
    gold = [("PAN", 0, 10)]
    pred = [("PAN", 0, 5), ("PAN", 5, 10)]
    assert dict(count(gold, pred, "overlap", {"PAN"})) == {"PAN": [1, 1, 0]}
    assert dict(count(gold, [("UPI", 0, 4)], "exact", {"PAN"})) == {"PAN": [0, 0, 1]}


def test_prf_and_macro_only_over_types_with_gold():
    assert prf(2, 2, 0) == (0.5, 1.0, 2 * 0.5 / 1.5)
    assert prf(0, 0, 0) == (0.0, 0.0, 0.0)
    res = evaluate([([("PAN", 0, 10)], [("PAN", 0, 10)])], "exact", {"PAN", "UPI"})
    assert res["PAN"][:3] == (1.0, 1.0, 1.0) and res["MACRO"][2] == 1.0 and res["UPI"][3] == 0


def test_baseline_has_no_checksum_context_or_allowlist():
    good = "29876543210" + verhoeff_check_digit("29876543210")
    bad = "298765432101" if good != "298765432101" else "298765432102"
    found = {(t, s) for t, s, _ in find(f"{good}, {bad}, order 9876543210 me@somebank")}
    types = [t for t, _ in found]
    assert types.count("AADHAAR") == 2 and "PHONE" in types and "UPI" in types
