from pii_shield.detectors.pan import PanDetector
from tests.helpers import found

D = PanDetector()
PAN = "ABCPE1234F"  # synthetic


def test_valid():
    assert found(D, f"My PAN is {PAN}.") == [PAN]


def test_all_holder_types():
    for c in "PCHFATBLJG":
        p = f"ABC{c}E1234F"
        assert found(D, p) == [p]


def test_invalid_holder_letter_rejected():
    assert found(D, "ABCXE1234F") == []


def test_lowercase_off_by_default_and_option():
    assert found(D, PAN.lower()) == []
    assert found(PanDetector(case_insensitive=True), PAN.lower()) == [PAN.lower()]


def test_boundaries():
    assert found(D, "X" + PAN) == []
    assert found(D, PAN + "9") == []
    assert found(D, f"({PAN})") == [PAN]


def test_context_boost():
    base = D.find(PAN)[0].confidence
    assert D.find(f"PAN: {PAN}")[0].confidence > base
    assert D.find(f"permanent account number {PAN}")[0].confidence > base
    assert D.find(f'{{"pan_number": "{PAN}"}}')[0].confidence > base


def test_wrong_shapes_rejected():
    assert found(D, "ABCPE12345") == []
    assert found(D, "ABCPE123F4F") == []


def test_confidence_is_a_clean_number():
    assert D.find(f"PAN: {PAN}")[0].confidence == 0.95
