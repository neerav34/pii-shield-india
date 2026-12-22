"""Non-gating performance guard (spec 10.9): records throughput, asserts only that it ran.

The real benchmark is bench/. Throughput depends on the machine, so nothing here fails on speed.
Run `pytest -s tests/test_perf_guard.py` to see the numbers.
"""

import time

from pii_shield import Shield

TEXT = (
    "Customer says: my PAN is ABCPE1234F, call +91 98765 43210 or mail a.b@example.com. "
    "Order ORD-2024-123456 shipped. Pay rahul@okaxis, IFSC HDFC0001234.\n"
)


def test_records_redact_and_restore_throughput(record_property, capsys):
    s = Shield()
    text = TEXT * (100_000 // len(TEXT))
    t0 = time.perf_counter()
    r = s.redact(text)
    redact_s = time.perf_counter() - t0
    t0 = time.perf_counter()
    back = s.restore(r.text, r.mapping)
    restore_s = time.perf_counter() - t0
    kb = len(text) / 1000
    record_property("redact_kb_per_s", round(kb / redact_s))
    record_property("restore_kb_per_s", round(kb / restore_s))
    with capsys.disabled():
        print(
            f"\n[perf-guard] redact {kb / redact_s:,.0f} KB/s, restore {kb / restore_s:,.0f} KB/s"
        )
    assert back == text and len(r.findings) > 0
