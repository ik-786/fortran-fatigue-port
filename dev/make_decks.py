"""Builds the input decks and the certified reports.

    python dev/make_decks.py            # needs gfortran
    python dev/make_decks.py --check    # rebuild in memory, fail if any committed file differs (CI)

Writes the example decks (environment/app/examples) and the hidden decks
(tests/decks), compiles legacy/fatlif.f with gfortran and stores the report
the Fortran program prints for each deck next to it. Those reports are the
reference: the task is to reproduce them exactly.

Every deck is generated from a fixed seed. The decks are written the way old
card decks were: values in fixed 10-column fields, some with a decimal point,
some relying on the implied decimal of the F10.2 descriptor, some with
embedded blanks, some cards short.
"""

from __future__ import annotations

import math
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "environment" / "app" / "legacy" / "fatlif.f"
EXAMPLES = ROOT / "environment" / "app" / "examples"
HIDDEN = ROOT / "tests" / "decks"


# --------------------------------------------------------------------------- card writing


def field_f2(cents: int, style: str, rng: random.Random) -> str:
    """One F10.2 field holding cents/100, written in the given style."""
    if style == "point":
        return f"{cents / 100:10.2f}"
    if style == "implied":  # no decimal point: F10.2 supplies it
        return f"{cents:10d}"
    if style == "short":  # fewer decimals, still with a point
        if cents % 10 == 0:
            return f"{cents / 100:10.1f}"
        return f"{cents / 100:10.2f}"
    if style == "blank":  # an embedded blank, ignored on input
        s = f"{cents:d}"
        if len(s) >= 3:
            k = rng.randrange(1, len(s))
            s = s[:k] + " " + s[k:]
        return s.rjust(10)
    if style == "left":  # left-justified with a point
        return f"{cents / 100:.2f}".ljust(10)
    raise ValueError(style)


def value_cards(cents: list[int], styles, rng: random.Random, short_last=False) -> list[str]:
    cards = []
    for i in range(0, len(cents), 8):
        chunk = cents[i:i + 8]
        cards.append("".join(field_f2(c, rng.choice(styles), rng) for c in chunk).rstrip())
    if short_last and cards:
        cards[-1] = cards[-1].rstrip()
    return cards


def header(title, ncase, imean, isn, nbin, su, sy, fat, m1, m2, nknee, ncut, scf_field):
    return [title[:72],
            f"{ncase:5d}{imean:5d}{isn:5d}{nbin:5d}",
            f"{su:10.1f}{sy:10.1f}{fat:10.1f}{m1:10.2f}{m2:10.2f}",
            f"{nknee:10d}{ncut:10d}" if nknee or ncut else "",
            scf_field]


def case_card(cid, npts, nrep, gate_cents, hrs_cents, gate_style="point", hrs_style="point"):
    rng = random.Random(0)
    return (f"{cid:<8.8}{npts:5d}{nrep:10d}" + field_f2(gate_cents, gate_style, rng)
            + field_f2(hrs_cents, hrs_style, rng))


# --------------------------------------------------------------------------- histories


def narrowband(rng, n, mean, amp, period, noise, quantum=1):
    out = []
    phase = rng.uniform(0, 2 * math.pi)
    a = amp
    for i in range(n):
        a += rng.gauss(0, amp * 0.04)
        a = min(max(a, amp * 0.3), amp * 1.8)
        v = mean + a * math.sin(2 * math.pi * i / period + phase) + rng.gauss(0, noise)
        out.append(int(round(v * 100 / quantum)) * quantum)
    return out


def spiky(rng, n, base, quantum=1):
    out = []
    v = 0.0
    for _ in range(n):
        v = 0.85 * v + rng.gauss(0, base)
        if rng.random() < 0.03:
            v += rng.choice([-1, 1]) * base * rng.uniform(4, 9)
        out.append(int(round(v * 100 / quantum)) * quantum)
    return out


def blocky(rng, n, levels, hold):
    """Piecewise-constant history on a coarse grid: many identical cycles."""
    out = []
    while len(out) < n:
        lv = rng.choice(levels)
        out += [lv] * rng.randint(1, hold)
    return out[:n]


# --------------------------------------------------------------------------- decks


def deck_crane_girder():
    rng = random.Random(11)
    lines = header("CRANE RUNWAY GIRDER, TOP FLANGE WELD AT STIFFENER, BAY 7", 2, 1, 1, 8,
                   470.0, 355.0, 80.0, 3.0, 5.0, 5000000, 100000000, "      2700")
    h1 = narrowband(rng, 180, 35.0, 40.0, 14.0, 3.0, quantum=50)
    lines.append(case_card("LIFT20T", len(h1), 9000, 500, 25, "point", "implied"))
    lines += value_cards(h1, ["point", "implied", "short"], rng)
    h2 = blocky(rng, 96, [-2500, -1250, 0, 1250, 2500, 3750, 5000], 3)
    lines.append(case_card("TRAVEL", len(h2), 25000, 0, 75))
    lines += value_cards(h2, ["point", "implied"], rng)
    return lines


def deck_bracket():
    rng = random.Random(5)
    lines = header("PUMP SKID BRACKET, FILLET WELD TOE, STRAIN GAUGE SG4", 1, 0, 1, 10,
                   510.0, 355.0, 71.0, 3.0, 5.0, 5000000, 100000000, "     1.000")
    h = narrowband(rng, 240, 0.0, 30.0, 9.0, 4.0)
    lines.append(case_card("RUN", len(h), 30000, 200, 1000))
    lines += value_cards(h, ["point"], rng)
    return lines


def deck_gerber_offshore():
    rng = random.Random(21)
    lines = header("JACKET BRACE K-JOINT, WAVE SCATTER BINS 1-3, GERBER, NO CUT-OFF", 3, 2, 2, 12,
                   490.0, 355.0, 90.0, 3.0, 5.0, 10000000, 0, "     1.950")
    for k, (mean, amp, nrep) in enumerate([(-40.0, 25.0, 30000), (10.0, 45.0, 8000), (60.0, 70.0, 4000)]):
        h = narrowband(rng, 300, mean, amp, 11.0 + 3 * k, 5.0, quantum=625 if k == 0 else 1)
        lines.append(case_card(f"SEA{k + 1}", len(h), nrep, 100, 300))
        lines += value_cards(h, ["point", "implied", "left"], rng)
    return lines


def deck_card_quirks():
    rng = random.Random(3)
    lines = header("RAIL BOGIE FRAME, DECK TRANSCRIBED FROM 1988 PUNCHED CARDS", 2, 1, 1, 0,
                   520.0, 355.0, 71.0, 3.0, 5.0, 0, 0, "    1 850")  # blank inside the SCF field
    h1 = spiky(rng, 150, 12.0)
    lines.append(case_card("CURVE", len(h1), 40000, 150, 50, "blank", "implied"))
    lines += value_cards(h1, ["blank", "implied", "point", "left"], rng)
    h2 = spiky(rng, 61, 20.0)  # last card short: the rest of it reads as blanks
    lines.append(case_card("SWITCH", len(h2), 30000, 0, 5))
    lines += value_cards(h2, ["implied", "blank"], rng, short_last=True)
    return lines


def deck_equal_cycles():
    rng = random.Random(8)
    lines = header("FLOOR BEAM CONNECTION, FOOTFALL LOADING, QUANTISED LOGGER", 2, 1, 1, 6,
                   430.0, 275.0, 63.0, 3.0, 5.0, 5000000, 100000000, "      1000")
    h1 = blocky(rng, 160, [-7500, -6250, -3750, -1250, 0, 1250, 3750, 6250, 7500], 2)
    lines.append(case_card("WALK", len(h1), 7000, 0, 100))
    lines += value_cards(h1, ["point", "implied"], rng)
    h2 = [(-6250 if i % 2 == 0 else 3750) for i in range(41)] + [-11250, 8750, -6250]
    lines.append(case_card("JUMP", len(h2), 5000, 0, 2))
    lines += value_cards(h2, ["implied"], rng)
    return lines


def deck_many_cases_overflow():
    rng = random.Random(13)
    lines = header("HIGHWAY BRIDGE CROSS GIRDER, 5 TRAFFIC CLASSES, 120 YEAR SPECTRUM", 5, 1, 1, 10,
                   490.0, 355.0, 71.0, 3.0, 5.0, 5000000, 100000000, "     2.450")
    for k in range(5):
        h = spiky(rng, 200 + 40 * k, 0.7 + 0.45 * k, quantum=625 if k % 2 else 25)
        lines.append(case_card(f"CLASS{k + 1}", len(h), 15000000 - 2500000 * k, 50 * k, 1))
        lines += value_cards(h, ["point", "implied"], rng)
    return lines


def deck_long_history():
    rng = random.Random(29)
    lines = header("WIND TURBINE TOWER FLANGE, 10 MIN RECORD AT 6.7 HZ, POWER PRODUCTION", 1, 1, 1, 25,
                   500.0, 355.0, 71.0, 3.0, 5.0, 5000000, 100000000, "     1.000")
    h = [a + b for a, b in zip(narrowband(rng, 4000, 20.0, 18.0, 37.0, 2.0),
                               narrowband(rng, 4000, 0.0, 6.0, 5.0, 1.5))]
    lines.append(case_card("DLC1.2", len(h), 52560, 30, 17))
    lines += value_cards(h, ["point", "implied"], rng)
    return lines


def deck_degenerate():
    rng = random.Random(2)
    lines = header("AUXILIARY FRAME, SCF BELOW ONE, ALL STRESSES SCALED TO ZERO", 1, 2, 1, 8,
                   470.0, 355.0, 56.0, 3.0, 5.0, 5000000, 100000000, "       850")
    h1 = narrowband(rng, 50, 10.0, 30.0, 7.0, 2.0)
    lines.append(case_card("SCF<1", len(h1), 1000, 0, 100))
    lines += value_cards(h1, ["point"], rng)
    return lines


def deck_scf_cases():
    rng = random.Random(17)
    lines = header("CRANE JIB, CONSTANT, LOW-RANGE AND OVERLOADED CASES, LONG SERVICE", 3, 1, 1, 0,
                   510.0, 355.0, 80.0, 3.0, 5.0, 0, 50000000, "     3.999")
    h1 = [1500] * 24
    lines.append(case_card("PARKED", len(h1), 100000, 0, 2400))
    lines += value_cards(h1, ["implied"], rng)
    h2 = narrowband(rng, 120, 5.0, 2.0, 6.0, 0.3)
    lines.append(case_card("WIND", len(h2), 2000000000, 0, 999999999, "point", "implied"))
    lines += value_cards(h2, ["point"], rng)
    h3 = spiky(rng, 200, 15.0)
    lines.append(case_card("LIFT", len(h3), 1000, 1000, 15))
    lines += value_cards(h3, ["point", "implied", "blank"], rng)
    return lines


EXAMPLE_DECKS = {"crane_girder": deck_crane_girder, "pump_bracket": deck_bracket}
HIDDEN_DECKS = {"gerber_offshore": deck_gerber_offshore, "card_quirks": deck_card_quirks,
                "equal_cycles": deck_equal_cycles, "many_cases_overflow": deck_many_cases_overflow,
                "long_history": deck_long_history, "scf_below_one": deck_degenerate,
                "constant_and_overload": deck_scf_cases}


def compile_legacy(tmp: Path) -> Path:
    exe = tmp / "fatlif"
    subprocess.run(["gfortran", "-O0", "-ffp-contract=off", "-std=legacy", "-o", str(exe), str(SOURCE)],
                   check=True)
    return exe


def main() -> int:
    check = "--check" in sys.argv
    stale = []
    if not shutil.which("gfortran"):
        print("gfortran is needed to produce the certified reports")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        exe = compile_legacy(Path(tmp))
        for folder, decks in ((EXAMPLES, EXAMPLE_DECKS), (HIDDEN, HIDDEN_DECKS)):
            folder.mkdir(parents=True, exist_ok=True)
            for name, build in decks.items():
                deck = "\n".join(build()) + "\n"
                proc = subprocess.run([str(exe)], input=deck, capture_output=True, text=True)
                if proc.returncode:
                    print(f"{name}: the Fortran program failed: {proc.stderr}")
                    return 1
                for path, text in ((folder / f"{name}.dat", deck), (folder / f"{name}.out", proc.stdout)):
                    if check:
                        if not path.exists() or path.read_text() != text:
                            stale.append(str(path.relative_to(ROOT)))
                    else:
                        path.write_text(text)
                print(f"{folder.relative_to(ROOT)}/{name}: {len(deck.splitlines())} cards, "
                      f"{len(proc.stdout.splitlines())} report lines")
    if stale:
        print("out of date:", ", ".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
