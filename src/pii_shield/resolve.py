from bisect import bisect_left, insort

from pii_shield.findings import Match

PRIORITY = {"AADHAAR": 0, "PAN": 1, "UPI": 2, "IFSC": 3, "EMAIL": 4, "PHONE": 5}


def resolve(matches: list[Match]) -> list[Match]:
    """Non-overlapping subset, sorted by start. Rules: docs/DECISIONS.md D1 and D5."""
    # 1) Drop any match strictly contained in a longer one (identical spans are ties, kept).
    ordered = sorted(matches, key=lambda m: (m.start, -m.end))
    kept: list[Match] = []
    reach = -1
    i = 0
    while i < len(ordered):
        j = i
        while (
            j < len(ordered)
            and ordered[j].start == ordered[i].start
            and ordered[j].end == ordered[i].end
        ):
            j += 1
        if reach < ordered[i].end:
            kept.extend(ordered[i:j])
            reach = ordered[i].end
        i = j

    # 2) Greedy by strength, type priority, length, position; skip anything overlapping a pick.
    def key(m: Match) -> tuple[bool, int, int, int]:
        return (not m.strong, PRIORITY.get(m.type, len(PRIORITY)), m.start - m.end, m.start)

    chosen: list[tuple[int, int]] = []
    out: list[Match] = []
    for m in sorted(kept, key=key):
        k = bisect_left(chosen, (m.start, m.end))
        if k > 0 and chosen[k - 1][1] > m.start:
            continue
        if k < len(chosen) and chosen[k][0] < m.end:
            continue
        insort(chosen, (m.start, m.end))
        out.append(m)
    return sorted(out, key=lambda m: m.start)
