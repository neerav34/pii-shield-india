from hypothesis import given, settings
from hypothesis import strategies as st

from pii_shield import Shield, ShieldConfig
from tests.helpers import make_aadhaar

AAD = make_aadhaar("29876543210")
IDENTS = [
    AAD,
    f"{AAD[:4]} {AAD[4:8]} {AAD[8:]}",
    "ABCPE1234F",
    "+91 98765 43210",
    "call 9876543210",
    "9876543210@ybl",
    "rahul.k@okaxis",
    "HDFC0001234",
    "ABCPE1234F@example.com",
    "mail a.b@example.com",
    "[PAN_1]",
    "[PHONE_2]",
    "[",
    "]",
    "PAN_1",
]
filler = st.text(alphabet="abc XYZ019\n.,:-_[]😀à", max_size=12)
texts = st.lists(st.one_of(filler, st.sampled_from(IDENTS)), max_size=14).map("".join)


@settings(max_examples=300)
@given(texts)
def test_round_trip(x):
    s = Shield()
    r = s.redact(x)
    assert s.restore(r.text, r.mapping) == x


@settings(max_examples=200)
@given(texts)
def test_round_trip_custom_format(x):
    s = Shield(ShieldConfig(token_format="<<{TYPE}:{N}>>"))
    r = s.redact(x)
    assert s.restore(r.text, r.mapping) == x


@settings(max_examples=200)
@given(st.lists(texts, min_size=1, max_size=4))
def test_round_trip_many_with_shared_mapping(xs):
    s = Shield()
    b = s.redact_many(xs)
    assert [s.restore(t, b.mapping) for t in b.texts] == xs


@settings(max_examples=300)
@given(st.lists(texts, min_size=1, max_size=3))
def test_findings_never_overlap_and_are_in_range(xs):
    b = Shield().redact_many(xs)
    for i, x in enumerate(xs):
        fs = [f for f in b.findings if f.source_index == i]
        for f in fs:
            assert 0 <= f.start < f.end <= len(x)
        for a, c in zip(fs, fs[1:], strict=False):
            assert a.end <= c.start


@given(texts)
def test_redaction_is_deterministic(x):
    assert Shield().redact(x).text == Shield().redact(x).text
