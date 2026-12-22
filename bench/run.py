"""python -m bench.run  ->  bench/results/RESULTS.md (auto-generated; never edit numbers by hand)."""

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import time
from importlib import metadata

from bench import handwritten
from bench.generate import generate
from bench.metrics import evaluate
from bench.systems import (
    ALL_TYPES,
    SHARED_TYPES,
    baseline_predictor,
    presidio_raw,
    shield_predictor,
)
from pii_shield import Shield, ShieldConfig, __version__

NAMES = {
    "pii_shield": "pii_shield",
    "regex": "regex baseline",
    "presidio0": "Presidio (cutoff 0.0)",
    "presidio4": "Presidio (cutoff 0.4)",
}
README_START, README_END = "<!-- RESULTS:START -->", "<!-- RESULTS:END -->"


def pct(sorted_vals: list[float], q: float) -> float:
    return sorted_vals[min(len(sorted_vals) - 1, int(q * len(sorted_vals)))]


def machine() -> str:
    chip = ""
    if sys.platform == "darwin":
        try:
            chip = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True
            ).stdout.strip()
        except OSError:
            pass
    return f"{platform.platform()}, {platform.machine()}, {chip or platform.processor() or 'cpu n/a'}, {os.cpu_count()} cores"


# --- accuracy ---------------------------------------------------------------------------------
def acc_table(title: str, docs_by_system: dict, types: set[str]) -> str:
    rows = [
        f"### {title}\n",
        "| system | type | gold | P (exact) | R (exact) | F1 (exact) | P (overlap) | R (overlap) | F1 (overlap) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, docs in docs_by_system.items():
        ex, ov = evaluate(docs, "exact", types), evaluate(docs, "overlap", types)
        for t in [*sorted(types), "MACRO"]:
            if ex[t][3] == 0 and t != "MACRO":
                continue
            e, o = ex[t], ov[t]
            label = "**macro**" if t == "MACRO" else t
            rows.append(
                f"| {NAMES[name]} | {label} | {e[3]} | {e[0]:.3f} | {e[1]:.3f} | {e[2]:.3f} "
                f"| {o[0]:.3f} | {o[1]:.3f} | {o[2]:.3f} |"
            )
    return "\n".join(rows) + "\n"


def macro(docs: list, mode: str, types: set[str]) -> float:
    return evaluate(docs, mode, types)["MACRO"][2]


# --- speed ------------------------------------------------------------------------------------
def make_text(items: list, kb: int) -> str:
    parts, size, i = [], 0, 0
    while size < kb * 1000:
        t = items[i % len(items)].text
        parts.append(t)
        size += len(t) + 1
        i += 1
    return "\n".join(parts)


def latency(fn, text: str, reps: int) -> tuple[float, float, float]:
    for _ in range(min(3, reps)):
        fn(text)
    ts = []
    for _ in range(reps):
        t0 = time.perf_counter()
        fn(text)
        ts.append((time.perf_counter() - t0) * 1000)
    ts.sort()
    return pct(ts, 0.5), pct(ts, 0.95), pct(ts, 0.99)


def speed_section(items: list, presidio, quick: bool) -> tuple[str, dict]:
    reps = {1: 20 if quick else 300, 10: 5 if quick else 60, 100: 3 if quick else 10}
    p_reps = {1: 3 if quick else 30, 10: 2 if quick else 10, 100: 1 if quick else 3}
    systems = {"pii_shield": shield_predictor(), "regex": baseline_predictor()}
    if presidio:
        systems["presidio0"] = lambda t: [(a, b, c) for a, b, c, _ in presidio(t)]
    rows = [
        "| system | text size | calls | p50 ms | p95 ms | p99 ms | throughput KB/s (p50) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    out: dict = {}
    for name, fn in systems.items():
        for kb in (1, 10, 100):
            n = (p_reps if name == "presidio0" else reps)[kb]
            p50, p95, p99 = latency(fn, make_text(items, kb), n)
            out[(name, kb)] = p50
            rows.append(
                f"| {NAMES[name]} | {kb} KB | {n} | {p50:.3f} | {p95:.3f} | {p99:.3f} | {kb / (p50 / 1000):,.0f} |"
            )
    return "\n".join(rows) + "\n", out


def stream_section(quick: bool) -> str:
    s = Shield()
    pans = " ".join(f"ABCPE{i:04d}F" for i in range(1, 13))
    m = s.redact(f"{pans} +91 98765 43210 a.b@example.com").mapping
    unit = "Here is the summary for [PAN_1]: the number [PHONE_1] is verified, mail [EMAIL_1]. See [docs](x) [PAN_12]! "
    text = unit * (40 if quick else 200)
    t0 = time.perf_counter()
    s.restore(text, m)
    whole_ms = (time.perf_counter() - t0) * 1000
    rows = [
        f"Output text: {len(text):,} chars containing {text.count('[PAN_') + text.count('[PHONE_') + text.count('[EMAIL_')} tokens. "
        f"Non-streaming `restore` of the whole text: {whole_ms:.2f} ms.\n",
        "| chunk size (chars) | chunks | feed p50 us | feed p99 us | total ms | peak held-back chars |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for size in (1, 4, 16, 64):
        chunks = [text[i : i + size] for i in range(0, len(text), size)]
        r = s.stream_restorer(m)
        ts = []
        t_all = time.perf_counter()
        out = []
        for c in chunks:
            t0 = time.perf_counter_ns()
            out.append(r.feed(c))
            ts.append((time.perf_counter_ns() - t0) / 1000)
        out.append(r.flush())
        total = (time.perf_counter() - t_all) * 1000
        assert "".join(out) == s.restore(text, m)  # the benchmark also re-checks equivalence
        ts.sort()
        rows.append(
            f"| {size} | {len(chunks):,} | {pct(ts, 0.5):.1f} | {pct(ts, 0.99):.1f} | {total:.1f} | {r.peak_held} |"
        )
    return "\n".join(rows) + "\n"


def mem_section(mb: float) -> str:
    def run(system: str, size: float) -> dict:
        out = subprocess.run(
            [sys.executable, "-m", "bench.mem", system, str(size)],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(out.stdout)

    base = run("none", 0)
    rows = [
        f"Fresh process per row; text built from the synthetic dataset. Empty process with the "
        f"benchmark imports: {base['rss_mb']} MB.\n",
        "| system | text | peak RSS MB | seconds |",
        "|---|---:|---:|---:|",
    ]
    for system in ("pii_shield", "regex"):
        r = run(system, mb)
        rows.append(
            f"| {NAMES[system]} | {r['chars'] / 1e6:.1f} MB | {r['rss_mb']} | {r['seconds']} |"
        )
    rows.append("| Presidio | n/a | n/a | n/a |")
    return (
        "\n".join(rows)
        + "\n\nPresidio is not measured at this size: spaCy refuses texts over 1,000,000 characters by default, so it would need chunking that changes what is being measured.\n"
    )


# --- main -------------------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1234)
    ap.add_argument("--size", type=int, default=5000)
    ap.add_argument("--quick", action="store_true", help="small, fast run (CI smoke test)")
    ap.add_argument("--no-presidio", action="store_true")
    ap.add_argument("--mem-mb", type=float, default=10)
    ap.add_argument("--out", default="bench/results/RESULTS.md")
    ap.add_argument("--update-readme", action="store_true")
    a = ap.parse_args()
    cmd = "python -m bench.run " + " ".join(sys.argv[1:])

    items = generate(a.size, a.seed)
    hand = handwritten.cases()
    shield_p, base_p = shield_predictor(), baseline_predictor()
    presidio, pinfo = (
        (None, {"error": "disabled with --no-presidio"}) if a.no_presidio else presidio_raw()
    )

    def predict(fn, texts):
        return [fn(t) for t in texts]

    texts = [i.text for i in items]
    htexts = [t for t, _ in hand]
    gold = [[tuple(g) for g in i.gold] for i in items]
    hgold = [g for _, g in hand]
    preds = {"pii_shield": predict(shield_p, texts), "regex": predict(base_p, texts)}
    hpreds = {"pii_shield": predict(shield_p, htexts), "regex": predict(base_p, htexts)}
    if presidio:
        raw, hraw = predict(presidio, texts), predict(presidio, htexts)
        for name, cut in (("presidio0", 0.0), ("presidio4", 0.4)):
            preds[name] = [[(t, s, e) for t, s, e, sc in r if sc >= cut] for r in raw]
            hpreds[name] = [[(t, s, e) for t, s, e, sc in r if sc >= cut] for r in hraw]

    def docs(p: dict, g: list, names: list[str], keep=None) -> dict:
        idx = [i for i in range(len(g)) if keep is None or keep(i)]
        return {n: [(g[i], p[n][i]) for i in idx] for n in names}

    ours = ["pii_shield", "regex"]
    everyone = [n for n in NAMES if n in preds]
    not_limit = lambda i: items[i].kind != "design_limit"  # noqa: E731
    neg_idx = [i for i, it in enumerate(items) if it.kind in ("hard_negative", "plain")]

    sec_a = acc_table(
        "A. Generated dataset, all six types, all cases", docs(preds, gold, ours), ALL_TYPES
    )
    sec_b = acc_table(
        "B. Generated dataset, excluding the design-limit cases",
        docs(preds, gold, ours, not_limit),
        ALL_TYPES,
    )
    sec_c = acc_table(
        "C. Generated dataset, entities both systems support (PAN, AADHAAR, EMAIL)",
        docs(preds, gold, everyone),
        SHARED_TYPES,
    )
    sec_d = acc_table("D. Hand-written set, all six types", docs(hpreds, hgold, ours), ALL_TYPES)
    sec_e = acc_table(
        "E. Hand-written set, shared entities", docs(hpreds, hgold, everyone), SHARED_TYPES
    )

    fp_rows = ["| system | spurious detections | per 1,000 texts |", "|---|---:|---:|"]
    for n in everyone:
        types = ALL_TYPES if n in ours else SHARED_TYPES
        k = sum(1 for i in neg_idx for s in preds[n][i] if s[0] in types)
        fp_rows.append(
            f"| {NAMES[n]}{'' if n in ours else ' (shared types only)'} | {k} | {1000 * k / max(1, len(neg_idx)):.1f} |"
        )

    speed_md, speed = speed_section(items, presidio, a.quick)
    stream_md = stream_section(a.quick)
    mem_md = mem_section(1 if a.quick else a.mem_mb)

    versions = {"python": platform.python_version(), "pii_shield": __version__}
    for pkg in ("presidio-analyzer", "spacy", "en_core_web_sm"):
        try:
            versions[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            versions[pkg] = "not installed"
    kinds = {
        k: sum(1 for i in items if i.kind == k)
        for k in ("positive", "design_limit", "hard_negative", "plain")
    }
    cfg = ShieldConfig()
    md = f"""# Benchmark results

Auto-generated by `{cmd}`. Do not edit by hand; re-run the command.

## Setup

- Seed: **{a.seed}**, generated texts: **{a.size}** ({kinds}), hand-written cases: **{len(hand)}**.
- Versions: {", ".join(f"{k} {v}" for k, v in versions.items())}.
- Machine: {machine()}.
- pii_shield config: defaults (`mobile_requires_context={cfg.mobile_requires_context}`, `case_insensitive_pan={cfg.case_insensitive_pan}`).
- Presidio: {json.dumps(pinfo)}. Indian recognizers added to the registry explicitly (they are not enabled by default); restricted to PAN, AADHAAR and EMAIL, the entities both systems support. Two score cutoffs are shown: 0.0 (library default) and 0.4 (my choice, not tuned).
- Commands: `python -m spacy download {pinfo.get("language") and "en_core_web_sm" or "en_core_web_sm"}`, then `{cmd}`.

## How to read this (limits of the evaluation)

- **Circularity.** The generated texts and the detector rules are written by the same author, and the hard negatives are shaped around known failure modes. Scores on generated data say how well the rules do on what their author anticipated, not how they do on the real world.
- **Design-limit cases** (lowercase PAN, bare phone numbers with no context word, UPI handles outside the allowlist) are labelled as identifiers in the gold data but the rules deliberately skip them. They lower recall in table A and are removed in table B.
- **Hand-written set** (D, E) is not produced by the generator's templates, but it has the same author, so it is not independent either.
- Accuracy numbers are deterministic for a seed. Timing and memory numbers depend on the machine and vary between runs.
- Detection only: Presidio's NLP pipeline does more than regex matching, so speed comparisons are between different amounts of work.

## Accuracy

{sec_a}
{sec_b}
{sec_c}
{sec_d}
{sec_e}
### F. Spurious detections on texts with no identifiers ({len(neg_idx)} hard-negative and plain texts)

{chr(10).join(fp_rows)}

## Speed (detection / redaction, one call per text)

{speed_md}
## Streaming restore overhead

{stream_md}
## Memory

{mem_md}"""
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w") as f:
        f.write(md)
    print(f"wrote {a.out}")

    if a.update_readme:
        rows = ["| system | entities | macro-F1 exact | macro-F1 overlap |", "|---|---|---:|---:|"]
        for n in ours:
            d = docs(preds, gold, [n])[n]
            rows.append(
                f"| {NAMES[n]} | all six | {macro(d, 'exact', ALL_TYPES):.3f} | {macro(d, 'overlap', ALL_TYPES):.3f} |"
            )
        for n in everyone:
            d = docs(preds, gold, [n])[n]
            rows.append(
                f"| {NAMES[n]} | PAN, AADHAAR, EMAIL | {macro(d, 'exact', SHARED_TYPES):.3f} | {macro(d, 'overlap', SHARED_TYPES):.3f} |"
            )
        sp = ["", "| system | 1 KB p50 ms | 100 KB p50 ms |", "|---|---:|---:|"]
        for n in [x for x in NAMES if (x, 1) in speed]:
            sp.append(f"| {NAMES[n]} | {speed[(n, 1)]:.3f} | {speed[(n, 100)]:.3f} |")
        block = (
            f"{README_START}\nSeed {a.seed}, {a.size} generated texts (macro-F1 on generated data; see limits in RESULTS.md).\n\n"
            + "\n".join(rows + sp)
            + f"\n{README_END}"
        )
        with open("README.md") as f:
            readme = f.read()
        if README_START in readme:
            readme = re.sub(
                f"{re.escape(README_START)}.*?{re.escape(README_END)}",
                lambda _: block,
                readme,
                flags=re.S,
            )
            with open("README.md", "w") as f:
                f.write(readme)
            print("updated README.md results block")


if __name__ == "__main__":
    main()
