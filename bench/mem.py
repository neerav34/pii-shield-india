"""Peak RSS for one system over N MB of text, in a fresh process: python -m bench.mem <sys> <MB>."""

import json
import resource
import sys
import time

from bench.generate import generate


def build_text(mb: float) -> str:
    target = int(mb * 1_000_000)
    parts: list[str] = []
    size = 0
    while size < target:
        for it in generate(2000, 99):
            parts.append(it.text)
            size += len(it.text) + 1
            if size >= target:
                break
    return "\n".join(parts)


def main() -> None:
    system, mb = sys.argv[1], float(sys.argv[2])
    text = build_text(mb) if mb > 0 else ""
    t0 = time.perf_counter()
    if system == "pii_shield":
        from bench.systems import shield_predictor

        shield_predictor()(text)
    elif system == "regex":
        from bench.baseline_regex import find

        find(text)
    elapsed = time.perf_counter() - t0
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    rss_mb = rss / 1e6 if sys.platform == "darwin" else rss / 1024  # bytes vs KB
    print(
        json.dumps({"rss_mb": round(rss_mb, 1), "seconds": round(elapsed, 2), "chars": len(text)})
    )


if __name__ == "__main__":
    main()
