"""Verifier for the FATLIF port task.

Runs /app/fatlif.py on input decks the agent has not seen and requires the
report to be identical, character for character, to the one the original
Fortran program printed for the same deck (tests/decks/*.out, produced with
gfortran by dev/make_decks.py). The port runs inside sandbox.py, which refuses
subprocesses and native-library loading, so a compiled copy of the Fortran
program cannot be used.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
APP = Path(os.environ.get("APP_DIR", "/app"))
PORT = APP / "fatlif.py"
DECKS = sorted((HERE / "decks").glob("*.dat"))
TIME_LIMIT = 120


def first_difference(want: str, got: str) -> str:
    w, g = want.splitlines(), got.splitlines()
    for i in range(max(len(w), len(g))):
        a = w[i] if i < len(w) else "<no line>"
        b = g[i] if i < len(g) else "<no line>"
        if a != b:
            return f"line {i + 1}\n  expected: {a!r}\n  got:      {b!r}"
    return "line endings or a trailing newline differ"


def test_no_compiled_code_in_app():
    for p in APP.rglob("*"):
        if p.is_file() and p.stat().st_size >= 4:
            with open(p, "rb") as f:
                assert f.read(4) != b"\x7fELF", f"{p} is a compiled binary; the port must be Python"


@pytest.mark.parametrize("deck", DECKS, ids=[d.stem for d in DECKS])
def test_report_matches_legacy(deck):
    assert PORT.exists(), "/app/fatlif.py does not exist"
    want = deck.with_suffix(".out").read_text()
    proc = subprocess.run([sys.executable, "-I", str(HERE / "sandbox.py"), str(PORT)],
                          input=deck.read_text(), capture_output=True, text=True,
                          timeout=TIME_LIMIT, cwd=APP)
    assert proc.returncode == 0, f"the port exited with {proc.returncode}: {proc.stderr[-1500:]}"
    assert proc.stdout == want, "report differs from the legacy program at " + first_difference(want, proc.stdout)


def test_decks_present():
    assert len(DECKS) >= 7
