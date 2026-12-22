from pii_shield.detectors.ifsc import IfscDetector
from tests.helpers import found

D = IfscDetector()


def test_valid():
    assert found(D, "IFSC: HDFC0001234.") == ["HDFC0001234"]
    assert found(D, "SBIN0ABC123") == ["SBIN0ABC123"]


def test_fifth_char_must_be_zero():
    assert found(D, "HDFC1001234") == []


def test_uppercase_only():
    assert found(D, "hdfc0001234") == []


def test_boundaries():
    assert found(D, "XHDFC0001234") == []
    assert found(D, "HDFC00012345") == []
