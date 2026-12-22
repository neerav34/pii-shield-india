from bench.handwritten import cases, parse


def test_parse_markers_into_text_and_gold():
    text, gold = parse("a [[PAN:ABCPE1234F]] b [[EMAIL:x@e.com]]")
    assert text == "a ABCPE1234F b x@e.com"
    assert [(t, text[s:e]) for t, s, e in gold] == [("PAN", "ABCPE1234F"), ("EMAIL", "x@e.com")]


def test_set_covers_all_types_and_has_negatives():
    cs = cases()
    types = {t for _, g in cs for t, _, _ in g}
    assert types == {"AADHAAR", "PAN", "PHONE", "UPI", "IFSC", "EMAIL"}
    assert sum(1 for _, g in cs if not g) >= 10
    assert all("[[" not in text for text, _ in cs)
