from pii_shield.detectors.upi import UpiDetector
from tests.helpers import found

D = UpiDetector()


def test_valid_handles():
    for s in ("rahul.k@okaxis", "9876543210@ybl", "a-b_c@paytm", "user99@OKSBI"):
        assert found(D, f"pay to {s} now") == [s]


def test_unknown_handle_rejected_but_configurable():
    assert found(D, "me@examplebank") == []
    assert found(UpiDetector(["examplebank"]), "me@examplebank") == ["me@examplebank"]


def test_email_is_not_upi():
    assert found(D, "me@ybl.com") == []
    assert found(D, "me@okaxis.co.in") == []


def test_trailing_period_ok():
    assert found(D, "pay rahul@ybl.") == ["rahul@ybl"]


def test_local_part_length_bounds():
    assert found(D, "a@ybl") == []
    assert found(D, "ab@ybl") == ["ab@ybl"]
    assert found(D, "x" * 65 + "@ybl") == []


def test_handle_prefix_of_longer_word_rejected():
    assert found(D, "me@yblx") == []
