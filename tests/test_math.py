#!/usr/bin/env python3
"""Every function key against an independent reference (tests/ref.py:
60-digit decimal arithmetic), over a grid of ordinary values, values at
the edges of each domain, and very large and small ones.

    python3 tests/test_math.py [-k substring] [-v]

The display must be the reference value correctly rounded to the digits
shown, within the function's allowance: a relative error in the value
itself of ALLOW (default 1e-18, about ten units in the last place of
SANE's extended format).  Where the reference is undefined or out of
range the calculator must say "Not a number".  Needs what
tests/test_calc.py needs.
"""
import sys
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ref                                              # noqa: E402
from common import Calc, keys_for, shot                 # noqa: E402

REL = D("1e-18")
EPS = D(2) ** -63           # one unit in the last place of an extended
TINY = D(2) ** -16445       # the spacing of extended's denormals
# Allowances beyond REL, each for a reason:
#   - the operand itself: the calculator holds the typed number rounded
#     to 64 bits, so the answer may be anywhere the function takes that
#     half-unit (ln 1.0000001 moves by 5e-13 of itself);
#   - results below 3.4e-4932 are denormal, spaced TINY apart;
#   - SANE reduces e^x by multiples of a 64-bit ln 2, which leaves an
#     error of about |ln result| units in the last place: e^700 is good
#     to 16 digits, not 19.  Everything built on e^x inherits it.
EXPLIKE = {"e^x", "10^x", "2^x", "sinh", "cosh", "x^y", "y^x", "root", "x!"}
ALLOW = {}


def wobble(f, *args):
    """How far f moves when each operand moves by its rounding error."""
    try:
        r = f(*args)
    except ref.NaN:
        return D(0)
    worst = D(0)
    for i, a in enumerate(args):
        if not isinstance(a, D):
            continue
        for k in (1 + EPS, 1 - EPS):
            try:
                worst = max(worst, abs(f(*args[:i], a * k, *args[i + 1:]) - r))
            except ref.NaN:
                pass
    return worst + TINY


def allow(name, r):
    a = ALLOW.get(name, REL)
    if name in EXPLIKE and r:
        a += abs(abs(r).ln()) * EPS
    return a

SMALL = ["1e-10", "0.001", "0.5", "1", "2", "7.5", "20", "31.9", "32", "40", "700", "-3", "-0.25"]
UN_GRID = {
    "x^2": ["0", "3", "-7", "1e-300", "1.5e2000", "123456.789", "1e2466", "1e2467"],
    "x^3": ["0", "3", "-7", "1e-300", "1.1e1600", "-2.5"],
    "1/x": ["3", "-7", "1e-300", "1e4000", "0.125", "0"],
    "sqrt": ["0", "2", "1e-300", "1e300", "144", "0.25", "-1", "1e4931"],
    "cbrt": ["0", "2", "27", "-27", "1e-300", "1e300", "-0.001"],
    "e^x": ["0", "1", "-1e-10", "1e-10", "-700", "700", "5000", "11000", "11356", "11357", "-11300", "-12000"],
    "10^x": ["0", "-5", "0.5", "3.7", "300", "4932", "4933", "-4950", "-0.5"],
    "2^x": ["0", "-10", "0.5", "100", "16383", "16384", "-16400", "3.3"],
    "ln": ["1e-300", "0.5", "1", "2", "1e300", "0", "-1", "1.0000001", "9e4931"],
    "log": ["1e-300", "0.5", "1", "2", "1000", "1e300", "0", "-1"],
    "log2": ["1e-300", "0.5", "1", "2", "1024", "1e300", "0", "-1"],
    "x!": ["0", "1", "5", "20", "25", "170", "171", "1000", "1754", "1755", "3.5", "-1", "0.5"],
    "sinh": SMALL + ["11356", "11357", "11358", "-11357", "12000"],
    "cosh": SMALL + ["0", "11356", "11357", "11358", "-11357"],
    "tanh": SMALL + ["0", "1e-300", "-40", "1e300"],
    "asinh": ["0", "1e-10", "0.5", "1", "1e5", "4e9", "5e9", "1e300", "-2", "-1e300", "1e4000"],
    "acosh": ["1", "1.000000000000001", "1.0000001", "2", "4e9", "5e9", "1e300", "1e4000", "0.5", "0", "-2"],
    "atanh": ["0", "1e-10", "0.5", "0.999999", "-0.999999", "0.9999999999", "1", "-1", "1.5"],
}
DEG_GRID = {
    "sin": ["0", "0.001", "1", "30", "44.999", "45", "60", "89.999", "90", "123.456", "179.999", "180",
            "270", "360", "720", "1e6", "-200", "-30", "1e-10", "36000030"],
    "cos": ["0", "0.001", "1", "30", "45", "60", "89.999", "90", "90.001", "120", "180", "270", "360",
            "1e6", "-200", "-60"],
    "tan": ["0", "0.001", "1", "30", "45", "60", "89.999", "90", "-90", "-270", "135", "180", "270", "-45", "1e6"],
    "asin": ["-1", "-0.999999", "-0.5", "0", "1e-10", "0.5", "0.999999", "1", "1.000001", "-2"],
    "acos": ["-1", "-0.999999", "-0.5", "0", "1e-10", "0.5", "0.999999", "1", "1.000001", "-2"],
    "atan": ["0", "1e-10", "1", "-1", "1e10", "-5", "1e300", "0.5773502691896258"],
}
RAD_GRID = {
    "sin": ["0", "1e-10", "0.5", "1", "3", "3.141592653589793", "100", "1e10", "-2"],
    "cos": ["0", "1e-10", "0.5", "1", "1.570796326794897", "3", "100", "1e10", "-2"],
    "tan": ["0", "1e-10", "0.5", "1", "1.5", "100", "-2"],
    "asin": ["-1", "-0.5", "0", "0.5", "1"],
    "acos": ["-1", "-0.5", "0", "0.5", "1"],
    "atan": ["0", "1", "-1", "1e10"],
}
BIN_GRID = {
    "+": [("0.1", "0.2"), ("1e300", "1e300"), ("9e4931", "9e4931"), ("1", "-1"), ("123456789", "0.987654321"),
          ("1e20", "1")],
    "-": [("0.3", "0.1"), ("1", "0.9"), ("1e-300", "1e-300"), ("5", "8"), ("1e16", "1")],
    "x": [("3", "4"), ("1e2466", "1e2466"), ("1e-2500", "1e-2500"), ("-7", "0.5"), ("123456789", "987654321")],
    "/": [("1", "3"), ("2", "3"), ("1", "0"), ("0", "0"), ("-7", "2"), ("1e-4000", "1e900"), ("22", "7")],
    "x^y": [("2", "10"), ("2", "0.5"), ("1.0000001", "1e7"), ("9", "0.5"), ("10", "-3"), ("2.5", "3.5"),
            ("-2", "3"), ("-2", "2"), ("-2", "0.5"), ("0", "0"), ("0", "5"), ("0", "-1"), ("2", "16383"),
            ("2", "16384"), ("-8", "-1"), ("1.5", "40000"), ("0.5", "-20000"), ("10", "4931"), ("7", "1")],
    "y^x": [("2", "3"), ("0.5", "2"), ("3", "-2")],
    "root": [("2", "2"), ("27", "3"), ("2", "0.5"), ("1e300", "7"), ("-8", "3"), ("-8", "2"), ("8", "-3"),
             ("0", "3"), ("5", "0"), ("-32", "5"), ("-8", "32769"), ("16", "4"), ("-1", "1.5")],
    "logy": [("8", "2"), ("100", "10"), ("2", "8"), ("5", "0.5"), ("0", "10"), ("5", "1"), ("5", "0"),
             ("-5", "2"), ("5", "-2"), ("1e300", "10")],
}


def main():
    flt = sys.argv[sys.argv.index("-k") + 1] if "-k" in sys.argv else ""
    verbose = "-v" in sys.argv
    c = Calc()
    fails, worst, n = 0, [], 0

    def judge(what, shown, r, rel, abs_slack=D(0)):
        nonlocal fails, n
        n += 1
        slack = (abs(r) * rel + abs_slack) if r is not None else D(0)
        nd = c.digits
        ok, units = ref.shown_ok(shown, r, nd, slack)
        # (the calculator's own count of the digits it showed is only
        # believed when 16 could not have fitted)
        if ok and r is not None and nd != 16:            # (Scientific always has room for 16)
            ok = False
            what += f" [only {nd} digits shown]"
        if r is not None and units is not None:
            worst.append((units, what, shown))
        if not ok or verbose:
            want = "Not a number" if r is None else ref.fmt_float(r, c.digits)
            print(f"{'ok  ' if ok else 'FAIL'} {what:34} -> {shown!r} (reference {want!r}"
                  + (f", {units:.2f} units of the last digit" if units is not None else "") + ")", flush=True)
        if not ok:
            fails += 1

    def typed(x):
        """Type a number; every key of it must be taken (a refused
        digit would test a different number from the reference's)."""
        nonlocal fails
        b0 = c.beeps
        c.keys(keys_for(x))
        if c.beeps != b0:
            print(f"FAIL typing {x}: a key was refused (display {c.display!r})", flush=True)
            fails += 1

    def value(f, *args):
        try:
            return f(*args)
        except ref.NaN:
            return None

    try:
        c.reset("Scientific")
        for name, grid in UN_GRID.items():
            if flt and flt not in name:
                continue
            for x in grid:
                c.clear()
                typed(x)
                if c.word("ErrFlag"):
                    if abs(D(x)) > ref.MAX_EXT:         # (not a number extended holds)
                        continue
                    print(f"FAIL typing {x}: {c.display!r}", flush=True)
                    fails += 1
                    continue
                c.fn(name)
                X = ref.ext(D(x))                       # (what the calculator holds)
                r = value(ref.UNARY[name], X)
                judge(f"{name}({x})", c.display, r, allow(name, r), TINY)
        for deg, grids in ((True, DEG_GRID), (False, RAD_GRID)):
            if bool(c.word("RadMode")) == deg:
                c.click("Rad")
            for name, grid in grids.items():
                if flt and flt not in name:
                    continue
                for x in grid:
                    c.clear()
                    typed(x)
                    c.fn(name)
                    inv = name.startswith("a")
                    arg = D(x) if not deg or inv else D(x) * ref.PI / 180
                    slack = D("2e-19") * max(D(1), abs(arg))
                    if name == "tan":                   # (d tan = d x / cos^2)
                        r0 = value(ref.TRIG[name], D(x), deg)
                        slack *= 1 + (r0 * r0 if r0 is not None else 0)
                    if inv and deg:
                        slack *= 60
                    judge(f"{name}({x}) {'deg' if deg else 'rad'}", c.display,
                          value(ref.TRIG[name], ref.ext(D(x)), deg), ALLOW.get(name, REL), slack + TINY)
        if c.word("RadMode"):
            c.click("Rad")
        for name, grid in BIN_GRID.items():
            if flt and flt not in name:
                continue
            for x, y in grid:
                c.clear()
                typed(x)
                if name in "+-x/":
                    c.click(name)
                else:
                    c.fn(name)
                typed(y)
                c.key("=")
                r = value(ref.BINARY[name], ref.ext(D(x)), ref.ext(D(y)))
                judge(f"{x} {name} {y}", c.display, r, allow(name, r), TINY)
        if c.word("Second"):
            c.click("2nd")
        worst.sort(reverse=True)
        print(f"{n} evaluations; largest errors, in units of the last digit shown:")
        for units, what, shown in worst[:10]:
            print(f"    {units:6.2f}  {what} = {shown}")
    finally:
        c.close()
    print(f"{fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
