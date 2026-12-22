from hypothesis import given, settings
from hypothesis import strategies as st

from pii_shield import Shield, ShieldConfig

FORMATS = ["[{TYPE}_{N}]", "<<{TYPE}:{N}>>", "{TYPE}_{N}", "#{TYPE}{N}"]
DELIMITED = FORMATS[:2]


def make(fmt="[{TYPE}_{N}]"):
    """Shield + mapping holding 12 PANs, 1 phone, 1 email (so PAN_1 vs PAN_12 is ambiguous)."""
    s = Shield(ShieldConfig(token_format=fmt))
    pans = " ".join(f"ABCPE{i:04d}F" for i in range(1, 13))
    r = s.redact(f"{pans} +91 98765 43210 a.b@example.com")
    return s, r.mapping


def stream(s, mapping, chunks):
    r = s.stream_restorer(mapping)
    return "".join(r.feed(c) for c in chunks) + r.flush()


TEXT = "ok [PAN_1] and [PHONE_1][EMAIL_1] 😀[PAN_12]😀 [PAN_99] [link](x) [ end"


def test_every_split_point_and_single_chars():
    s, m = make()
    want = s.restore(TEXT, m)
    for i in range(len(TEXT) + 1):
        assert stream(s, m, [TEXT[:i], TEXT[i:]]) == want
    assert stream(s, m, list(TEXT)) == want


def test_adjacent_tokens_and_unknown_untouched():
    s, m = make()
    assert stream(s, m, ["[PAN_1][PHO", "NE_1] [PAN_", "99]"]) == s.restore(
        "[PAN_1][PHONE_1] [PAN_99]", m
    )
    assert "[PAN_99]" in stream(s, m, ["[PAN_", "99]"])


def test_lone_bracket_is_emitted_by_flush():
    s, m = make()
    r = s.stream_restorer(m)
    assert r.feed("see [") == "see "
    assert r.flush() == "["


def test_non_prefix_text_released_immediately():
    s, m = make()
    r = s.stream_restorer(m)
    assert r.feed("[PA") == ""  # could still become [PAN_1]
    assert r.feed("1") == "[PA1"  # `[PA1` cannot grow into a token
    assert r.feed("[a") == "[a"


def test_empty_chunks_and_unicode():
    s, m = make()
    assert stream(s, m, ["", "é[PAN", "", "_1]ü", ""]) == s.restore("é[PAN_1]ü", m)


def test_long_text_without_brackets_is_not_buffered():
    s, m = make()
    r = s.stream_restorer(m)
    big = "x" * 200_000
    assert r.feed(big) == big
    assert r.peak_held == 0


def test_held_tail_is_bounded_by_token_length():
    s, m = make()
    r = s.stream_restorer(m)
    for _ in range(1000):
        r.feed("[PAN_")
        assert r.peak_held <= r._window
    r.flush()


def test_stats_and_shield_counters():
    s, m = make()
    r = s.stream_restorer(m)
    r.feed("[PAN_1] [PAN_77] PAN_2 and PHO")
    r.feed("NE_1")
    r.flush()
    assert (r.stats.restored, r.stats.unknown, r.stats.altered) == (1, 1, 2)
    assert s.counters.restore_calls == 1 and s.counters.unrestored_altered == 2


def test_reusable_after_flush():
    s, m = make()
    r = s.stream_restorer(m)
    assert r.feed("[PAN_1]") == "ABCPE0001F" and r.flush() == ""
    assert r.feed("[PAN_2]") == "ABCPE0002F" and r.flush() == ""


def test_empty_mapping_passes_everything_through():
    s = Shield()
    m = s.redact("nothing here").mapping
    assert stream(s, m, ["[PAN_1", "] x"]) == "[PAN_1] x"


def pieces_for(fmt, mapping):
    toks = mapping.tokens()
    unknown = fmt.replace("{TYPE}", "PAN").replace("{N}", "99")
    partials = [t[:i] for t in toks[:3] for i in range(1, len(t))]
    bare = ["PAN_1", "PAN_12", "PAN1", "PHONE_1"]
    filler = ["a", " ", "\n", "[", "]", "<", ">", "#", "_", "1", "2", "9", "é", "😀", "PAN", "[PAN"]
    return toks + [unknown] + partials + bare + filler


@settings(max_examples=400, deadline=None)
@given(st.data())
def test_streaming_equals_full_restore_for_any_chunking(data):
    fmt = data.draw(st.sampled_from(FORMATS))
    s, m = make(fmt)
    text = "".join(data.draw(st.lists(st.sampled_from(pieces_for(fmt, m)), max_size=25)))
    cuts = sorted(
        data.draw(st.lists(st.integers(0, len(text)), max_size=10))
    )  # dups = empty chunks
    chunks = [text[a:b] for a, b in zip([0, *cuts], [*cuts, len(text)], strict=True)]
    want, want_stats = s.restore_with_stats(text, m)
    r = s.stream_restorer(m)
    got = "".join(r.feed(c) for c in chunks) + r.flush()
    assert got == want
    if fmt in DELIMITED:  # stats are only exact for delimited formats (docs/DECISIONS.md D4)
        assert r.stats == want_stats


@settings(max_examples=150, deadline=None)
@given(st.data())
def test_every_split_point_property(data):
    fmt = data.draw(st.sampled_from(FORMATS))
    s, m = make(fmt)
    text = "".join(data.draw(st.lists(st.sampled_from(pieces_for(fmt, m)), max_size=12)))
    want = s.restore(text, m)
    for i in range(len(text) + 1):
        assert stream(s, m, [text[:i], text[i:]]) == want
    assert stream(s, m, list(text)) == want
