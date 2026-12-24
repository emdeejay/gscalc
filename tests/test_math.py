#!/usr/bin/env python3
"""Every function key against an independent reference (tests/ref.py:
60-digit decimal arithmetic), over a grid of ordinary values, values at
the edges of each domain, and very large and small ones.

    python3 tests/test_math.py [-k substring] [--shards N] [--junit-xml FILE] [-v]

The display must be the reference value correctly rounded to the digits
shown, within the function's allowance: a relative error in the value
itself of ALLOW (default 1e-18, about ten units in the last place of
SANE's extended format).  Where the reference is undefined or out of
range the calculator must say "Not a number".

It runs on the console test target (build/CalcTest: the NDA's engine
with no window, under gstest; see harness/calctest.py).  An evaluation
is one case of several steps (clear; type the number; press the
function), with a look at the calculator after each, and the whole
grid is two tables for gstest's batch API: the one in degrees, the one
in radians.  Before the console target this file clicked every function in the
NDA's window.  Needs `pip install -r requirements-test.txt` and
`python3 build.py --console`.
"""
import sys
import time
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import ref                                              # noqa: E402


def keys_for(*args, **kw):
    """tests/common.keys_for, found when it is first called: common is the
    window's harness, which needs gstest's desktop driver to import, and
    what is here that needs no machine (the judging, which fidelity's
    self-test uses on a checkout with nothing installed) must not."""
    from common import keys_for as real
    return real(*args, **kw)


from harness.calctest import Step, run_stepped, WIDTHS  # noqa: E402

ESC = "\x1b"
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


class Eval:
    """One evaluation: its steps, and what to make of them.

    what     its name in the output ("sin(30) deg")
    steps    clear; then the operands and keys in turn
    typed    [(index of the step that types a number, the number)]: a
             key of it refused (a beep) is a failure, since the
             calculator would then hold a different number from the
             reference's
    r, rel, abs_slack   the reference value (None: "Not a number"), and
             the allowance
    out_of_range        the operand is not a number extended holds: if
             typing it is an error, there is nothing to evaluate"""

    def __init__(self, what, steps, typed, r, rel, abs_slack, out_of_range=False, need_number=False):
        self.what, self.steps, self.typed = what, steps, typed
        self.r, self.rel, self.abs_slack = r, rel, abs_slack
        self.out_of_range, self.need_number = out_of_range, need_number

    def assess(self, steps, bad):
        """What was seen after each step, and the invariants broken at
        the end -> (verdict, lines to print if it failed, the line for
        -v, units of the last digit or None, what was shown).  The
        verdict is "pass", "fail", or "skip": the operand was not a
        number extended holds, and typing it said so.  The same
        whichever road the keys took."""
        fails = []
        # every key of a number must be taken (a refused digit would test a
        # different number from the reference's)
        for at, x in self.typed:
            if steps[at].beeps != steps[at - 1].beeps:
                fails.append(f"FAIL typing {x}: a key was refused (display {steps[at].display!r})")
        if self.need_number and steps[1].err:
            if self.out_of_range:                    # (not a number extended holds)
                return ("fail" if fails else "skip"), fails, "", None, steps[1].display
            return "fail", fails + [f"FAIL typing {self.typed[0][1]}: {steps[1].display!r}"], "", None, \
                steps[1].display
        last = steps[-1]
        r, what, shown, nd = self.r, self.what, last.display, last.digits
        slack = (abs(r) * self.rel + self.abs_slack) if r is not None else D(0)
        ok, units = ref.shown_ok(shown, r, nd, slack)
        # (the calculator's own count of the digits it showed is only
        # believed when 16 could not have fitted)
        if ok and r is not None and nd != 16:            # (Scientific always has room for 16)
            ok = False
            what += f" [only {nd} digits shown]"
        if bad:
            ok = False
            what += " [" + "; ".join(bad) + "]"
        want = "Not a number" if r is None else ref.fmt_float(r, nd)
        line = (f"{'ok  ' if ok else 'FAIL'} {what:34} -> {shown!r} (reference {want!r}"
                + (f", {units:.2f} units of the last digit" if units is not None else "") + ")")
        if not ok:
            fails.append(line)
        return ("fail" if fails else "pass"), fails, line, (units if r is not None else None), shown

    # (a tests/test_fuzz.py Case, as far as tests/fidelity.py needs one)
    @property
    def name(self):
        return self.what

    @property
    def keys(self):
        return "".join(st.script for st in self.steps)

    def judge(self, steps, final):
        verdict, fails, _, _, shown = self.assess(steps, final.bad)
        return verdict != "fail", fails, shown, ""


def value(f, *args):
    try:
        return f(*args)
    except ref.NaN:
        return None


CLEAR = Step("", prefix=ESC + ESC)


def grid(flt):
    """-> (the evaluations in degrees, those in radians), each in the
    order the window's run made them.  (The unary and the two-operand
    grids ran in degrees.)"""
    deg, rad = [], []
    for name, values in UN_GRID.items():
        if flt and flt not in name:
            continue
        for x in values:
            X = ref.ext(D(x))                       # (what the calculator holds)
            r = value(ref.UNARY[name], X)
            deg.append(Eval(f"{name}({x})", [CLEAR, Step(keys_for(x)), Step("{fn:" + name + "}")],
                            [(1, x)], r, allow(name, r), TINY,
                            out_of_range=abs(D(x)) > ref.MAX_EXT, need_number=True))
    for in_deg, grids, out in ((True, DEG_GRID, deg), (False, RAD_GRID, rad)):
        for name, values in grids.items():
            if flt and flt not in name:
                continue
            for x in values:
                inv = name.startswith("a")
                arg = D(x) if not in_deg or inv else D(x) * ref.PI / 180
                slack = D("2e-19") * max(D(1), abs(arg))
                if name == "tan":                   # (d tan = d x / cos^2)
                    r0 = value(ref.TRIG[name], D(x), in_deg)
                    slack *= 1 + (r0 * r0 if r0 is not None else 0)
                if inv and in_deg:
                    slack *= 60
                out.append(Eval(f"{name}({x}) {'deg' if in_deg else 'rad'}",
                                [CLEAR, Step(keys_for(x)), Step("{fn:" + name + "}")], [(1, x)],
                                value(ref.TRIG[name], ref.ext(D(x)), in_deg), ALLOW.get(name, REL),
                                slack + TINY))
    two = []
    for name, pairs in BIN_GRID.items():
        if flt and flt not in name:
            continue
        for x, y in pairs:
            op = "{" + name + "}" if name in "+-x/" else "{fn:" + name + "}"
            r = value(ref.BINARY[name], ref.ext(D(x)), ref.ext(D(y)))
            two.append(Eval(f"{x} {name} {y}",
                            [CLEAR, Step(keys_for(x)), Step(op), Step(keys_for(y)), Step("=")],
                            [(1, x), (3, y)], r, allow(name, r), TINY))
    return deg + two, rad, len(deg)


def generators(flt=""):
    """The grid as tests/fidelity.py wants it (-k math): two tables of
    cases, each with the state its machine starts in."""
    from test_fuzz import Generator
    in_deg, in_rad, _ = grid(flt)
    out = []
    for name, evs, keys in (("math (degrees)", in_deg, ""), ("math (radians)", in_rad, "{Rad}")):
        g = Generator(name, None, "Scientific")
        g.keys, g.make = keys, (lambda seed, n, evs=evs: evs)
        out.append(g)
    return out


def main():
    arg = lambda name, default: (sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default)
    flt, shards, xml = arg("-k", ""), int(arg("--shards", 1)), arg("--junit-xml", "")
    verbose = "-v" in sys.argv
    widths = WIDTHS.read_bytes() if WIDTHS.exists() and "--own-digits" not in sys.argv else None
    fails, worst, n, junit, t0 = 0, [], 0, [], time.monotonic()
    in_deg, in_rad, n_first = grid(flt)
    stats_d, stats_r = {}, {}
    got_deg = run_stepped([e.steps for e in in_deg], mode="Scientific", widths=widths, shards=shards,
                          stats=stats_d) if in_deg else []
    got_rad = run_stepped([e.steps for e in in_rad], mode="Scientific", keys="{Rad}", widths=widths,
                          shards=shards, stats=stats_r) if in_rad else []
    # (in the order the window's run printed them: unary, degrees, radians, two operands)
    order = list(zip(in_deg[:n_first], got_deg[:n_first])) + list(zip(in_rad, got_rad)) \
        + list(zip(in_deg[n_first:], got_deg[n_first:]))

    from test_console import invariants
    for ev, got in order:
        if got.why:                                  # crashed, hung, cut short: no result at all
            fails += 1
            print(f"FAIL {ev.what}: {'; '.join(got.why)}", flush=True)
            if got.hang is not None:
                print(str(got.hang), flush=True)
            junit.append((ev.what, "fail", "; ".join(got.why)))
            continue
        verdict, lines, line, units, shown = ev.assess(got.steps, invariants(got.final))
        for text in lines:                           # (each is a failure, as the window's run counted)
            fails += 1
            print(text, flush=True)
        if verdict == "skip":
            continue
        if line:
            n += 1
            if units is not None:
                worst.append((units, ev.what, shown))
            if verbose and verdict == "pass":
                print(line, flush=True)
        junit.append((ev.what, verdict, "\n".join(lines)))
    worst.sort(reverse=True)
    print(f"{n} evaluations; largest errors, in units of the last digit shown:")
    for units, what, shown in worst[:10]:
        print(f"    {units:6.2f}  {what} = {shown}")
    secs = sum(s.get("seconds", 0) for s in (stats_d, stats_r))
    print(f"{len(order)} cases in {secs:.2f} s on the console target, "
          f"{sum(s.get('boots', 0) for s in (stats_d, stats_r))} machine(s); "
          f"{time.monotonic() - t0:.1f} s in all")
    if xml:
        from gstest import xunit
        cases = [xunit.Case(what, outcome, why.split("\n")[0], why, None, "math")
                 for what, outcome, why in junit]
        Path(xml).write_text(xunit.junit_xml(cases, "gscalc.math", seconds=time.monotonic() - t0))
    print(f"{fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
