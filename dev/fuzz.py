"""Checks the reference port against the Fortran program on random decks.

    python dev/fuzz.py [N]      # needs gfortran, default 60 decks

Each deck mixes the options, card styles and history shapes that
make_decks.py uses, with random sizes and seeds. Any report that differs from
gfortran's by a single character is printed with the first differing line.
"""

from __future__ import annotations

import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dev"))
import make_decks as M  # noqa: E402


def random_deck(seed: int) -> str:
    rng = random.Random(1000 + seed)
    ncase = rng.randint(1, 4)
    lines = M.header(f"RANDOM DECK {seed}", ncase, rng.choice([0, 1, 2]), rng.choice([1, 2]),
                     rng.choice([0, 5, 10, 20, 30]), rng.choice([430.0, 490.0, 510.0]), 355.0,
                     rng.choice([56.0, 71.0, 80.0, 90.0]), 3.0, 5.0, rng.choice([0, 5000000, 10000000]),
                     rng.choice([0, 100000000, 50000000]),
                     rng.choice(["     1.000", "      2700", "     1.950", "   1 500", "     3.200", "       900"]))
    for k in range(ncase):
        n = rng.randint(5, 800)
        kind = rng.choice(["narrowband", "spiky", "blocky"])
        if kind == "narrowband":
            h = M.narrowband(rng, n, rng.uniform(-60, 60), rng.uniform(5, 80), rng.uniform(4, 30),
                             rng.uniform(0, 8), quantum=rng.choice([1, 25, 625]))
        elif kind == "spiky":
            h = M.spiky(rng, n, rng.uniform(3, 25), quantum=rng.choice([1, 50]))
        else:
            h = M.blocky(rng, n, [rng.randrange(-8000, 8000, 625) for _ in range(6)], 3)
        lines.append(M.case_card(f"C{k}", n, rng.choice([1, 1000, 500000, 9000000, 2000000000]),
                                 rng.choice([0, 100, 500, 1234]), rng.choice([1, 25, 100, 99999]),
                                 rng.choice(["point", "implied", "blank"]), rng.choice(["point", "implied"])))
        lines += M.value_cards(h, ["point", "implied", "short", "blank", "left"], rng,
                               short_last=rng.random() < 0.3)
    return "\n".join(lines) + "\n"


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        exe = M.compile_legacy(Path(tmp))
        for seed in range(n):
            deck = random_deck(seed)
            want = subprocess.run([str(exe)], input=deck, capture_output=True, text=True)
            got = subprocess.run([sys.executable, str(ROOT / "solution" / "fatlif.py")], input=deck,
                                 capture_output=True, text=True)
            if want.returncode or got.returncode or want.stdout != got.stdout:
                bad += 1
                print(f"deck {seed}: reports differ")
                for a, b in zip(want.stdout.splitlines(), got.stdout.splitlines()):
                    if a != b:
                        print(f"  fortran: {a!r}\n  python:  {b!r}")
                        break
    print(f"{n} random decks, {bad} differ")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
