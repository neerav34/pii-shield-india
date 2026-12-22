from pii_shield.detectors.phone import PhoneDetector
from tests.helpers import found

D = PhoneDetector()


def test_prefixed_always_matches():
    for s in ("+91 98765 43210", "+919876543210", "+91-98765-43210"):
        assert found(D, f"x {s} y") == [s]


def test_other_prefixes_and_separators_need_no_context():
    for s in ("919876543210", "09876543210", "98765 43210", "98765-43210"):
        assert found(D, f"id {s} z") == [s]


def test_bare_needs_context():
    assert found(D, "order 9876543210 shipped") == []
    assert found(D, "call 9876543210") == ["9876543210"]
    assert found(D, "9876543210 is my mobile") == ["9876543210"]
    assert found(D, '{"phone_number": "9876543210"}') == ["9876543210"]


def test_context_can_be_disabled():
    assert found(PhoneDetector(requires_context=False), "order 9876543210") == ["9876543210"]


def test_must_start_6_to_9():
    assert found(D, "+91 5876543210") == []
    assert found(D, "call 1234567890") == []


def test_digit_boundaries():
    assert found(D, "call 98765432101") == []
    assert found(D, "call 19876543210") == []


def test_strong_flag():
    assert D.find("+91 9876543210")[0].strong
    assert D.find("mobile 919876543210")[0].strong
    assert not D.find("id 919876543210")[0].strong
    assert not D.find("call 9876543210")[0].strong
