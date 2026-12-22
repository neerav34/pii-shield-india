"""Every accuracy number quoted in the README prose must appear in the generated RESULTS.md."""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_numbers_in_readme_prose_are_in_results():
    readme = (ROOT / "README.md").read_text()
    results = (ROOT / "bench/results/RESULTS.md").read_text()
    prose = re.sub(r"<!-- RESULTS:START -->.*?<!-- RESULTS:END -->", "", readme, flags=re.S)
    prose = prose[prose.index("What the numbers say") :]
    prose = prose[: prose.index("## Choosing a token format")]
    numbers = set(re.findall(r"\b\d\.\d{3}\b|\b\d{2,3}\.\d\b", prose))
    assert numbers, "expected quoted numbers"
    missing = [n for n in numbers if n not in results]
    assert not missing, f"README quotes numbers not in RESULTS.md: {missing}"
