from pii_shield.detectors.aadhaar import AadhaarDetector
from tests.helpers import found, make_aadhaar

D = AadhaarDetector()


def fmt(n, sep):
    return sep.join([n[:4], n[4:8], n[8:]])


def test_plain_spaced_hyphen(aadhaar):
    for s in (aadhaar, fmt(aadhaar, " "), fmt(aadhaar, "-")):
        assert found(D, f"my id {s} ok") == [s]


def test_bad_checksum_rejected(aadhaar):
    bad = aadhaar[:-1] + str((int(aadhaar[-1]) + 1) % 10)
    assert found(D, bad) == []


def test_first_digit_must_be_2_to_9():
    for first in "01":
        assert found(D, make_aadhaar(first + "9876543210")) == []


def test_mixed_separators_rejected(aadhaar):
    assert found(D, f"{aadhaar[:4]} {aadhaar[4:8]}-{aadhaar[8:]}") == []


def test_digit_boundaries(aadhaar):
    assert found(D, aadhaar + "7") == []
    assert found(D, "7" + aadhaar) == []
    assert found(D, aadhaar + ".") == [aadhaar]


def test_not_sliced_from_16_digit_number(aadhaar):
    assert found(D, fmt(aadhaar, " ") + " 4321") == []
    assert found(D, "4321 " + fmt(aadhaar, " ")) == []


def test_two_in_one_text(aadhaar):
    other = make_aadhaar("37654321098")
    assert found(D, f"{aadhaar}, {other}") == [aadhaar, other]


def test_context_raises_confidence(aadhaar):
    plain = D.find(f"ref {aadhaar}")[0].confidence
    ctx = D.find(f"Aadhaar: {aadhaar}")[0].confidence
    assert ctx > plain
