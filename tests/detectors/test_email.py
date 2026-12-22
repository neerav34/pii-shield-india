from pii_shield.detectors.email import EmailDetector
from tests.helpers import found

D = EmailDetector()


def test_valid():
    for s in ("a.b+tag@example.com", "x_y@mail.example.co.in", "A@B-C.ORG"):
        assert found(D, f"write to {s}, thanks") == [s]


def test_trailing_period_excluded():
    assert found(D, "mail me@example.com.") == ["me@example.com"]


def test_domain_needs_dot():
    assert found(D, "me@localhost") == []
    assert found(D, "rahul@okaxis") == []


def test_upi_is_not_email():
    assert found(D, "pay rahul@ybl now") == []


def test_no_match_without_local_or_tld():
    assert found(D, "@example.com") == []
    assert found(D, "me@example.c") == []
