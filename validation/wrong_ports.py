"""Plausible but wrong ports, each one edit away from the reference port.

Each entry is what a careful translation that misses one property of the
Fortran program would produce. scripts/run_local.py builds every variant
from solution/fatlif.py and requires it to score 0, which shows that the
hidden decks notice each of these mistakes on its own.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WrongPort:
    name: str
    fixed: str
    broken: str
    what: str


WRONG_PORTS = [
    WrongPort("double_precision",
              "f32 = np.float32\n",
              "f32 = float\n",
              "does all REAL arithmetic in double precision"),
    WrongPort("scf_not_truncated",
              "fkt = f32(kt)",
              "fkt = scf",
              "scales the stresses by the SCF as read, missing that KT is an implicit INTEGER"),
    WrongPort("python_round",
              "mcls = nint(f32(cm[k] / f32(25.0)))",
              "mcls = round(float(f32(cm[k] / f32(25.0))))",
              "rounds the mean class with Python's round (halves to even) instead of NINT"),
    WrongPort("no_implied_decimal",
              'digits, scale = mant or "0", d',
              'digits, scale = mant or "0", 0',
              "reads an F field without a decimal point as a whole number"),
    WrongPort("blanks_as_zeros",
              's = text.replace(" ", "")\n    if kind == "I"',
              's = text.strip().replace(" ", "0")\n    if kind == "I"',
              "treats embedded blanks in numeric fields as zeros (BZ) instead of ignoring them (BN)"),
    WrongPort("stable_sort",
              """            idx = list(range(nc))
            ntop = min(10, nc)
            for i in range(ntop):
                for j in range(i + 1, nc):
                    if cd[idx[j]] > cd[idx[i]]:
                        idx[i], idx[j] = idx[j], idx[i]
""",
              """            idx = sorted(range(nc), key=lambda k: -float(cd[k]))
            ntop = min(10, nc)
""",
              "ranks the most damaging cycles with a stable sort"),
    WrongPort("pass_counter_per_case",
              "            cr, cm, cn, nhalf, ipass = self.rainfl(pv)",
              "            self.ncall = 0\n            cr, cm, cn, nhalf, ipass = self.rainfl(pv)",
              "restarts the RAINFL pass counter for every load case (misses DATA implying SAVE)"),
    WrongPort("no_integer_wrap",
              "def i32(n: int) -> int:\n    \"\"\"Wrap to a 32-bit signed integer.\"\"\"\n",
              "def i32(n: int) -> int:\n    \"\"\"Wrap to a 32-bit signed integer.\"\"\"\n    return n\n",
              "lets INTEGER products and sums grow past 32 bits"),
    WrongPort("percent_rounded",
              "ipct = (100 * npv) // npts",
              "ipct = round(100 * npv / npts)",
              "rounds the retention percentage instead of using integer division"),
    WrongPort("residue_full_cycles",
              """            cm.append(f32(f32(stk[i + 1] + stk[i]) / two))
            cn.append(f32(0.5))""",
              """            cm.append(f32(f32(stk[i + 1] + stk[i]) / two))
            cn.append(f32(1.0))""",
              "counts the rainflow residue as full cycles"),
    WrongPort("free_format_cards",
              "                text = rec[col:col + w].ljust(w)",
              "                text = (rec.split() + [''] * 99)[len(out) % max(1, len(fields))].rjust(w) "
              "if kind != 'A' else rec[col:col + w].ljust(w)",
              "splits cards on whitespace instead of reading fixed columns"),
]


def apply(source: str, ports) -> str:
    for p in ports:
        n = source.count(p.fixed)
        if n != 1:
            raise ValueError(f"{p.name}: expected exactly one match, found {n}")
        source = source.replace(p.fixed, p.broken)
    return source
