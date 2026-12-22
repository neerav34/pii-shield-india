import pathlib
import runpy

DEMO = pathlib.Path(__file__).resolve().parent.parent / "examples" / "fastapi_demo.py"


def test_demo_upstream_sees_tokens_and_client_sees_values(capsys, monkeypatch):
    monkeypatch.setenv("PII_SHIELD", "on")
    runpy.run_path(str(DEMO), run_name="__main__")
    out = capsys.readouterr().out.splitlines()
    upstream = next(line for line in out if line.startswith("2."))
    assert "[PAN_1]" in upstream and "ABCPE1234F" not in upstream and "98765" not in upstream
    assert sum("The PAN you gave me, ABCPE1234F, looks valid." in line for line in out) == 2


def test_demo_with_shield_off_leaks_as_expected(capsys, monkeypatch):
    monkeypatch.setenv("PII_SHIELD", "off")
    runpy.run_path(str(DEMO), run_name="__main__")
    upstream = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("2."))
    assert "ABCPE1234F" in upstream  # proves the on/off flag really changes what upstream sees
