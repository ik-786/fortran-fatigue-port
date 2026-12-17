"""Python port of FATLIF 3.4 (fatigue life from stress histories).

    python fatlif.py < deck.dat > report.txt

The report matches the Fortran program character for character. That means
reproducing what the Fortran actually does, not what its comments say:

- REAL variables are IEEE single precision and every operation on them is
  rounded to single precision; DOUBLE PRECISION ones are doubles.
- Variables are typed implicitly: names starting with I-N are INTEGER, so
  ``KT = SCF`` truncates the stress concentration factor.
- Formatted input follows Fortran edit rules: blanks inside a numeric field
  are ignored, an empty field is zero, and an F field without a decimal point
  has an implied one (F10.2 reads ``12345`` as 123.45).
- INTEGER arithmetic is 32-bit two's complement and wraps; integer division
  truncates; NINT rounds halves away from zero.
- The RAINFL pass counter is initialised by DATA, so it is saved across calls
  and keeps counting from one load case to the next.
- The "ten most damaging" table uses the program's exchange sort, which is
  not stable, so cycles with equal damage come out in its order.
- Output follows gfortran's F, E, D and I editing.
"""

from __future__ import annotations

import math
import sys
from fractions import Fraction

import numpy as np

f32 = np.float32


# --------------------------------------------------------------------------- numbers


def to_f32(x) -> np.float32:
    """Round an exact value (Fraction, int or float) to the nearest float32, ties to even."""
    if isinstance(x, Fraction):
        if x == 0:
            return f32(0.0)
        c = f32(float(x))  # within one float32 step of the answer
        best = None
        for cand in (np.nextafter(c, f32(-np.inf)), c, np.nextafter(c, f32(np.inf))):
            err = abs(Fraction(float(cand)) - x)
            if best is None or err < best[0] or (err == best[0] and _even(cand) and not _even(best[1])):
                best = (err, cand)
        return f32(best[1])
    return f32(x)


def _even(v: np.float32) -> bool:
    return int(np.array(v, dtype=np.float32).view(np.int32)) & 1 == 0


def i32(n: int) -> int:
    """Wrap to a 32-bit signed integer."""
    n &= 0xFFFFFFFF
    return n - 0x100000000 if n & 0x80000000 else n


def nint(x) -> int:
    x = float(x)
    return int(math.floor(x + 0.5)) if x >= 0 else -int(math.floor(-x + 0.5))


def ftrunc(x) -> int:
    return int(float(x))  # INT(): toward zero


# --------------------------------------------------------------------------- formatted input


class Cards:
    def __init__(self, text: str) -> None:
        self.lines = text.splitlines()
        self.pos = 0

    def record(self) -> str:
        if self.pos >= len(self.lines):
            raise EOFError("end of input deck")
        line = self.lines[self.pos]
        self.pos += 1
        return line

    def read(self, fields, count=None):
        """Read with a list of (kind, width, decimals) descriptors. With count, the
        descriptor list is reused over as many records as needed (format reversion)."""
        out = []
        n = len(fields) if count is None else count
        while len(out) < n:
            rec = self.record()
            col = 0
            for kind, w, d in fields:
                if len(out) >= n:
                    break
                text = rec[col:col + w].ljust(w)
                col += w
                out.append(_convert(kind, text, d))
        return out


def _convert(kind: str, text: str, d: int):
    if kind == "A":
        return text
    s = text.replace(" ", "")
    if kind == "I":
        return i32(int(s)) if s not in ("", "+", "-") else 0
    if s in ("", "+", "-"):
        return f32(0.0)
    s = s.upper().replace("D", "E")
    mant, exp = s, 0
    if "E" in s:
        mant, e = s.split("E", 1)
        exp = int(e) if e not in ("", "+", "-") else 0
    else:
        # an exponent may also start with a sign after the first digit: 1.5+2
        for k in range(1, len(s)):
            if s[k] in "+-":
                mant, exp = s[:k], int(s[k:])
                break
    sign = -1 if mant.startswith("-") else 1
    mant = mant.lstrip("+-")
    if "." in mant:
        ip, fp = mant.split(".", 1)
        digits, scale = (ip + fp) or "0", len(fp)
    else:
        digits, scale = mant or "0", d
    value = Fraction(sign * int(digits), 10 ** scale) * Fraction(10) ** exp
    return to_f32(value)


# --------------------------------------------------------------------------- formatted output


def fI(n: int, w: int) -> str:
    s = str(n)
    return "*" * w if len(s) > w else s.rjust(w)


def fF(x, w: int, d: int) -> str:
    v = float(x)
    s = f"{abs(v):.{d}f}"
    if s.startswith("0") and d > 0:
        s_short = s[1:]
    else:
        s_short = s
    neg = v < 0 or (v == 0 and math.copysign(1.0, v) < 0)
    body = ("-" if neg else "") + s
    if len(body) > w:
        body = ("-" if neg else "") + s_short
    return "*" * w if len(body) > w else body.rjust(w)


def fE(x, w: int, d: int, p: int = 0, letter: str = "E") -> str:
    v = float(x)
    neg = v < 0 or (v == 0 and math.copysign(1.0, v) < 0)
    a = abs(v)
    if p == 0:
        if a == 0:
            mant, e = "0." + "0" * d, 0
        else:
            m, ex = f"{a:.{d - 1}e}".split("e")
            mant, e = "0." + m.replace(".", ""), int(ex) + 1
    else:  # 1P: one digit before the point
        if a == 0:
            mant, e = "0." + "0" * d, 0
        else:
            m, ex = f"{a:.{d}e}".split("e")
            mant, e = m, int(ex)
    if abs(e) <= 99:
        es = f"{letter}{'-' if e < 0 else '+'}{abs(e):02d}"
    else:
        es = f"{'-' if e < 0 else '+'}{abs(e):03d}"
    body = ("-" if neg else "") + mant + es
    if len(body) > w and p == 0 and mant.startswith("0."):
        body = ("-" if neg else "") + mant[1:] + es
    return "*" * w if len(body) > w else body.rjust(w)


# --------------------------------------------------------------------------- program


class Fatlif:
    def __init__(self, deck: str) -> None:
        self.cards = Cards(deck)
        self.out: list[str] = []
        self.ncall = 0  # DATA NCALL /0/ in RAINFL: saved between calls

    def w(self, line: str = "") -> None:
        self.out.append(line)

    # ---- subroutines ----

    @staticmethod
    def pkvly(s, npts, gate):
        pv = [s[0]]
        idir = 0
        for i in range(1, npts):
            d = f32(s[i] - pv[-1])
            if idir == 0:
                if d != 0 and abs(d) >= gate:
                    idir = -1 if d < 0 else 1
                    pv.append(s[i])
            elif f32(d * f32(idir)) > 0:
                pv[-1] = s[i]
            elif d != 0 and abs(d) >= gate:
                idir = -idir
                pv.append(s[i])
        return pv

    def rainfl(self, pv):
        self.ncall += 1
        cr, cm, cn = [], [], []
        nhalf = 0
        stk = []
        two = f32(2.0)
        for p in pv:
            stk.append(p)
            while len(stk) >= 3:
                x = abs(f32(stk[-1] - stk[-2]))
                y = abs(f32(stk[-2] - stk[-3]))
                if x < y:
                    break
                cr.append(y)
                cm.append(f32(f32(stk[-2] + stk[-3]) / two))
                if len(stk) == 3:
                    cn.append(f32(0.5))
                    nhalf += 1
                    stk.pop(0)
                else:
                    cn.append(f32(1.0))
                    last = stk[-1]
                    del stk[-3:]
                    stk.append(last)
        for i in range(len(stk) - 1):
            cr.append(abs(f32(stk[i + 1] - stk[i])))
            cm.append(f32(f32(stk[i + 1] + stk[i]) / two))
            cn.append(f32(0.5))
            nhalf += 1
        return cr, cm, cn, nhalf, self.ncall

    def eqrng(self, r, sm):
        sa = f32(r / f32(2.0))
        sar = sa
        one = f32(1.0)
        if self.imean == 1 and sm > 0:
            sar = f32(sa / f32(one - f32(sm / self.su)))
        elif self.imean == 2:
            q = f32(sm / self.su)
            sar = f32(sa / f32(one - f32(q * q)))
        return f32(f32(2.0) * sar)

    def damone(self, sr):
        if sr <= 0:
            return f32(0.0)
        if sr >= self.sd:
            dn = 2.0e6 * (float(self.fat) / float(sr)) ** float(self.xm1)
        else:
            dn = float(self.nknee) * (float(self.sd) / float(sr)) ** float(self.xm2)
            if self.isn == 1 and dn > float(self.ncut):
                return f32(0.0)
        return f32(1.0 / dn)

    # ---- main program ----

    def run(self) -> str:
        c = self.cards
        (title,) = c.read([("A", 72, 0)])
        ncase, self.imean, self.isn, nbin = c.read([("I", 5, 0)] * 4)
        self.su, self.sy, self.fat, self.xm1, self.xm2 = c.read([("F", 10, 0)] * 5)
        self.nknee, self.ncut = c.read([("I", 10, 0)] * 2)
        (scf,) = c.read([("F", 10, 3)])
        if nbin <= 0:
            nbin = 10
        if nbin > 20:
            nbin = 20
        if self.nknee <= 0:
            self.nknee = 5000000
        if self.ncut <= 0:
            self.ncut = 100000000
        self.sd = f32(float(self.fat) * (2.0e6 / float(self.nknee)) ** (1.0 / float(self.xm1)))
        kt = ftrunc(scf)  # KT is INTEGER by implicit typing
        fkt = f32(kt)

        self.w(" FATLIF 3.4   FATIGUE LIFE FROM STRESS HISTORIES")
        self.w(" " + title)
        self.w("")
        self.w(" ULTIMATE STRENGTH   " + fF(self.su, 10, 1) + " MPA")
        self.w(" YIELD STRENGTH      " + fF(self.sy, 10, 1) + " MPA")
        self.w(" FAT CLASS (2E6)     " + fF(self.fat, 10, 1) + " MPA")
        self.w(" SLOPES M1, M2       " + fF(self.xm1, 6, 2) + fF(self.xm2, 6, 2))
        self.w(" KNEE AT             " + fI(self.nknee, 10) + " CYCLES, RANGE " + fF(self.sd, 9, 3))
        self.w(" CUT-OFF AT          " + fI(self.ncut, 10) + " CYCLES")
        self.w(" SCF                 " + fF(scf, 10, 3) + "   APPLIED AS " + fI(kt, 3))
        if self.imean == 0:
            self.w(" MEAN STRESS         NONE")
        if self.imean == 1:
            self.w(" MEAN STRESS         GOODMAN")
        if self.imean == 2:
            self.w(" MEAN STRESS         GERBER")
        self.w(" S-N CURVE           BILINEAR WITH CUT-OFF" if self.isn == 1
               else " S-N CURVE           BILINEAR, NO CUT-OFF")

        dtot = 0.0
        htot = f32(0.0)
        ntotr = 0
        for ic in range(1, ncase + 1):
            caseid, npts, nrep, gate, hrs = c.read([("A", 8, 0), ("I", 5, 0), ("I", 10, 0),
                                                    ("F", 10, 2), ("F", 10, 2)])
            npts = min(npts, 4000)
            s = c.read([("F", 10, 2)] * 8, count=npts)
            s = [f32(v * fkt) for v in s]
            smax = max(s)
            smin = min(s)

            pv = self.pkvly(s, npts, gate)
            npv = len(pv)
            ipct = (100 * npv) // npts
            nrev = i32(nrep * npv)
            ntotr = i32(ntotr + nrev)

            cr, cm, cn, nhalf, ipass = self.rainfl(pv)
            nc = len(cr)
            full = f32(0.0)
            dblk = f32(0.0)
            rmax = f32(0.0)
            ce, cd = [], []
            for k in range(nc):
                full = f32(full + cn[k])
                ce.append(self.eqrng(cr[k], cm[k]))
                cd.append(f32(cn[k] * self.damone(ce[k])))
                dblk = f32(dblk + cd[k])
                if cr[k] > rmax:
                    rmax = cr[k]

            self.w("")
            self.w(" CASE" + fI(ic, 3) + "  " + caseid + "   POINTS" + fI(npts, 6) + "   REPEATS"
                   + fI(nrep, 10) + "   HOURS/BLOCK" + fF(hrs, 9, 2) + "   GATE" + fF(gate, 8, 2))
            self.w("   MAX " + fF(smax, 10, 2) + "  MIN " + fF(smin, 10, 2) + "  PEAK-VALLEY POINTS"
                   + fI(npv, 6) + " (" + fI(ipct, 3) + " PCT)" + "  REVERSALS IN LIFE" + fI(nrev, 12))
            self.w("   RAINFLOW PASS" + fI(ipass, 4) + ":" + fI(nc, 6) + " RANGES," + fF(full, 9, 1)
                   + " FULL CYCLES," + fI(nhalf, 5) + " HALF CYCLES")

            if rmax > 0:
                bw = f32(rmax / f32(nbin))
                hc = [f32(0.0)] * nbin
                hd = [f32(0.0)] * nbin
                for k in range(nc):
                    ib = ftrunc(f32(cr[k] / bw)) + 1
                    if ib > nbin:
                        ib = nbin
                    hc[ib - 1] = f32(hc[ib - 1] + cn[k])
                    hd[ib - 1] = f32(hd[ib - 1] + cd[k])
                self.w("")
                self.w("    BIN      FROM        TO      CYCLES        DAMAGE")
                for j in range(1, nbin + 1):
                    r1 = f32(bw * f32(j - 1))
                    r2 = f32(bw * f32(j))
                    self.w(" " + fI(j, 6) + fF(r1, 10, 2) + fF(r2, 10, 2) + fF(hc[j - 1], 12, 1)
                           + fE(hd[j - 1], 14, 5))

            # exchange sort of the first ten places, as in the Fortran (not stable)
            idx = list(range(nc))
            ntop = min(10, nc)
            for i in range(ntop):
                for j in range(i + 1, nc):
                    if cd[idx[j]] > cd[idx[i]]:
                        idx[i], idx[j] = idx[j], idx[i]
            if ntop > 0:
                self.w("")
                self.w("   RANK CYCLE     RANGE      MEAN CLS  EQ.RANGE  CYCLES   DAMAGE/BLOCK")
            for i in range(ntop):
                k = idx[i]
                mcls = nint(f32(cm[k] / f32(25.0)))
                self.w(" " + fI(i + 1, 6) + fI(k + 1, 6) + fF(cr[k], 10, 2) + fF(cm[k], 10, 2)
                       + fI(mcls, 4) + fF(ce[k], 10, 2) + fF(cn[k], 8, 1) + fE(cd[k], 15, 5, p=1))

            dcase = float(dblk) * float(nrep)
            dtot = dtot + dcase
            htot = f32(htot + f32(hrs * f32(nrep)))
            self.w("")
            if dblk > 0:
                blocks = f32(f32(1.0) / dblk)
                self.w("   DAMAGE PER BLOCK " + fE(dblk, 14, 6) + "   IN LIFE " + fE(dcase, 14, 6)
                       + "   BLOCKS TO FAILURE " + fE(blocks, 12, 4))
            else:
                self.w("   DAMAGE PER BLOCK " + fE(dblk, 14, 6) + "   IN LIFE " + fE(dcase, 14, 6)
                       + "   NO DAMAGING CYCLES")

        self.w("")
        self.w("")
        self.w(" ALL" + fI(ncase, 3) + " CASES   HOURS" + fF(htot, 14, 1) + "   REVERSALS" + fI(ntotr, 12)
               + "   DAMAGE" + fE(dtot, 16, 8, letter="D"))
        if dtot > 0:
            flife = f32(float(htot) / dtot)
            self.w(" FATIGUE LIFE " + fE(flife, 13, 5, p=1) + " HOURS")
            self.w(" *** DESIGN LIFE NOT MET ***" if dtot >= 1.0 else " DESIGN LIFE MET")
        else:
            self.w(" NO FATIGUE DAMAGE")
        return "\n".join(self.out) + "\n"


def main() -> int:
    sys.stdout.write(Fatlif(sys.stdin.read()).run())
    return 0


if __name__ == "__main__":
    sys.exit(main())
