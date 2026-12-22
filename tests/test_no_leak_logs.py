import logging

import pytest

from pii_shield import Shield, ShieldConfig
from tests.helpers import make_aadhaar

AAD = make_aadhaar("29876543210")
RAW = [AAD, "ABCPE1234F", "+91 98765 43210", "rahul.k@okaxis", "HDFC0001234", "a.b@example.com"]
TEXT = " | ".join(RAW)


def test_logs_and_reprs_never_contain_raw_values(caplog):
    caplog.set_level(logging.DEBUG)
    s = Shield()
    r = s.redact(TEXT)
    out, stats = s.restore_with_stats(r.text, r.mapping)
    assert out == TEXT
    blobs = [
        caplog.text,
        repr(r),
        repr(r.findings),
        repr(r.mapping),
        str(r.mapping),
        repr(stats),
        repr(s.counters),
        repr(s.config),
    ]
    for raw in RAW:
        for b in blobs:
            assert raw not in b
    assert len(r.findings) == len(RAW)


def test_exceptions_do_not_contain_raw_values():
    with pytest.raises(ValueError) as e:
        ShieldConfig(token_format="ABCPE1234F")
    assert "ABCPE1234F" not in str(e.value)


def test_mapping_clear_drops_values():
    s = Shield()
    r = s.redact(TEXT)
    r.mapping.clear()
    assert s.restore(r.text, r.mapping) == r.text
