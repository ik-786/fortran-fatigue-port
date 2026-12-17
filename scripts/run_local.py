"""Runs the task's verifier on this machine, without Docker.

    python scripts/run_local.py --oracle          # reference port, expect reward 1
    python scripts/run_local.py --null            # no port, expect reward 0
    python scripts/run_local.py --wrong NAME      # reference with one plausible mistake, expect 0
    python scripts/run_local.py --solution FILE   # any candidate port
    python scripts/run_local.py --all             # all of the above, fails on any surprise
    python scripts/run_local.py --matrix          # which hidden deck catches which mistake

It mirrors the container layout in a scratch directory (APP_DIR, TESTS_DIR,
LOGS_DIR). Docker is the reference way to run the task; this is for fast
iteration and for CI.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "validation"))
import wrong_ports  # noqa: E402

REFERENCE = ROOT / "solution" / "fatlif.py"


def variant(name: str) -> str:
    port = next(p for p in wrong_ports.WRONG_PORTS if p.name == name)
    return wrong_ports.apply(REFERENCE.read_text(), [port])


def run(mode: str, name: str | None = None, candidate: Path | None = None, quiet: bool = False) -> int:
    with tempfile.TemporaryDirectory(prefix="flp_") as tmp:
        tmp = Path(tmp)
        app, tests, logs = tmp / "app", tmp / "tests", tmp / "logs"
        shutil.copytree(ROOT / "environment" / "app", app)
        shutil.copytree(ROOT / "tests", tests)
        env = {**os.environ, "APP_DIR": str(app), "TESTS_DIR": str(tests), "LOGS_DIR": str(logs)}
        if mode == "oracle":
            subprocess.run(["bash", str(ROOT / "solution" / "solve.sh")], env=env, check=True)
        elif mode == "wrong":
            (app / "fatlif.py").write_text(variant(name))
        elif mode == "candidate":
            shutil.copy(candidate, app / "fatlif.py")
        proc = subprocess.run(["bash", str(tests / "test.sh")], env=env, capture_output=True, text=True)
        reward = int((logs / "reward.txt").read_text().strip())
        if not quiet:
            print(proc.stdout[-3000:])
        return reward


def matrix() -> int:
    decks = sorted((ROOT / "tests" / "decks").glob("*.dat"))
    print("| mistake | " + " | ".join(f"`{d.stem}`" for d in decks) + " | caught by |")
    print("|---|" + "---|" * (len(decks) + 1))
    problems = 0
    for port in [None] + wrong_ports.WRONG_PORTS:
        code = REFERENCE.read_text() if port is None else wrong_ports.apply(REFERENCE.read_text(), [port])
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "fatlif.py"
            f.write_text(code)
            row = []
            for d in decks:
                p = subprocess.run([sys.executable, str(f)], input=d.read_text(), capture_output=True,
                                   text=True, timeout=300)
                if p.returncode:
                    row.append("crash")
                elif p.stdout != d.with_suffix(".out").read_text():
                    row.append("**differs**")
                else:
                    row.append("-")
        n = sum(r != "-" for r in row)
        print(f"| {'reference' if port is None else '`' + port.name + '`'} | " + " | ".join(row) + f" | {n} |")
        problems += (port is None and n > 0) or (port is not None and n == 0)
    return 1 if problems else 0


def main() -> int:
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--oracle", action="store_true")
    g.add_argument("--null", action="store_true")
    g.add_argument("--wrong", choices=[w.name for w in wrong_ports.WRONG_PORTS])
    g.add_argument("--solution", type=Path)
    g.add_argument("--all", action="store_true")
    g.add_argument("--matrix", action="store_true")
    a = p.parse_args()
    if a.matrix:
        return matrix()
    if a.all:
        failures = 0
        checks = [("oracle", None, 1), ("null", None, 0)] + [("wrong", w.name, 0) for w in wrong_ports.WRONG_PORTS]
        for mode, name, want in checks:
            got = run(mode, name, quiet=True)
            label = mode if name is None else f"wrong {name}"
            print(f"{label:30s} reward {got} (want {want})  {'ok' if got == want else 'UNEXPECTED'}")
            failures += got != want
        return 1 if failures else 0
    if a.solution:
        reward = run("candidate", candidate=a.solution)
    else:
        reward = run("oracle" if a.oracle else "null" if a.null else "wrong", a.wrong)
    print(f"reward: {reward}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
