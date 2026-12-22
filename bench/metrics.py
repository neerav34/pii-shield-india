from collections import defaultdict

Span = tuple[str, int, int]  # (type, start, end)


def _overlaps(a: Span, b: Span) -> bool:
    return a[1] < b[2] and b[1] < a[2]


def count(gold: list[Span], pred: list[Span], mode: str, types: set[str]) -> dict[str, list[int]]:
    """Per-type [tp, fp, fn] for one document. mode: 'exact' or 'overlap' (one-to-one)."""
    out: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    g = [x for x in gold if x[0] in types]
    p = [x for x in pred if x[0] in types]
    used: set[int] = set()
    matched_pred: set[int] = set()
    for pi, ps in enumerate(sorted(p, key=lambda s: (s[1], s[2]))):
        for gi, gs in enumerate(g):
            if gi in used or gs[0] != ps[0]:
                continue
            if (gs == ps) if mode == "exact" else _overlaps(gs, ps):
                used.add(gi)
                matched_pred.add(pi)
                out[ps[0]][0] += 1
                break
    sp = sorted(p, key=lambda s: (s[1], s[2]))
    for pi, ps in enumerate(sp):
        if pi not in matched_pred:
            out[ps[0]][1] += 1
    for gi, gs in enumerate(g):
        if gi not in used:
            out[gs[0]][2] += 1
    return out


def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def evaluate(
    docs: list[tuple[list[Span], list[Span]]], mode: str, types: set[str]
) -> dict[str, tuple[float, float, float, int]]:
    """Per type (P, R, F1, gold_count) plus 'MACRO' over types that have gold spans."""
    tot: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for gold, pred in docs:
        for t, (tp, fp, fn) in count(gold, pred, mode, types).items():
            tot[t][0] += tp
            tot[t][1] += fp
            tot[t][2] += fn
    res = {}
    for t in sorted(types):
        tp, fp, fn = tot[t]
        res[t] = (*prf(tp, fp, fn), tp + fn)
    with_gold = [v for v in res.values() if v[3] > 0]
    n = len(with_gold) or 1
    res["MACRO"] = (
        sum(v[0] for v in with_gold) / n,
        sum(v[1] for v in with_gold) / n,
        sum(v[2] for v in with_gold) / n,
        sum(v[3] for v in with_gold),
    )
    return res
