from hypothesis import given
from hypothesis import strategies as st

from pii_shield.findings import Match
from pii_shield.resolve import PRIORITY, resolve


def m(t, s, e, strong=False):
    return Match(t, s, e, 1.0, strong)


def test_enclosing_beats_enclosed_regardless_of_priority():
    assert resolve([m("EMAIL", 0, 20), m("PAN", 0, 10)]) == [m("EMAIL", 0, 20)]
    assert resolve([m("UPI", 0, 20), m("AADHAAR", 3, 15)]) == [m("UPI", 0, 20)]


def test_partial_overlap_uses_type_priority():
    assert resolve([m("PHONE", 0, 10), m("AADHAAR", 5, 17)]) == [m("AADHAAR", 5, 17)]


def test_same_span_priority_and_strong_override():
    assert resolve([m("PHONE", 0, 12), m("AADHAAR", 0, 12)])[0].type == "AADHAAR"
    assert resolve([m("PHONE", 0, 12, True), m("AADHAAR", 0, 12)])[0].type == "PHONE"


def test_longer_then_earlier_on_ties():
    assert resolve([m("EMAIL", 5, 15), m("EMAIL", 0, 8)]) == [m("EMAIL", 5, 15)]
    assert resolve([m("EMAIL", 5, 13), m("EMAIL", 0, 8)]) == [m("EMAIL", 0, 8)]


def test_disjoint_kept_and_sorted():
    ms = [m("PAN", 20, 30), m("IFSC", 0, 11)]
    assert resolve(ms) == sorted(ms, key=lambda x: x.start)


spans = st.builds(
    lambda t, s, n, strong: Match(t, s, s + n, 1.0, strong),
    st.sampled_from(sorted(PRIORITY)),
    st.integers(0, 60),
    st.integers(1, 25),
    st.booleans(),
)


@given(st.lists(spans, max_size=30))
def test_never_overlaps_and_is_deterministic(ms):
    out = resolve(ms)
    for a, b in zip(out, out[1:], strict=False):
        assert a.end <= b.start
    assert resolve(list(reversed(ms))) == out
