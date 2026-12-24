#!/usr/bin/env python3
"""applecalc_cases.py -- the same keys through Apple's Calculator and
ours, side by side.

    python3 tools/applecalc_cases.py            # both, then the table
    python3 tools/applecalc_cases.py --ours     # ours again, Apple's as last run
    python3 tools/applecalc_cases.py --reuse    # the table from the last run
    python3 tools/applecalc_cases.py --basic    # (with any of those) Basic mode
    python3 tools/applecalc_cases.py --selftest # --basic's comparison rule: its own cases
    python3 tools/applecalc_cases.py --basic --fake 5= 4.6   # the last Basic table, as
                                                # if ours had shown 4.6 for "5=": must differ

Ours is in Classic mode, which is Apple's Calculator: the display after
every key must be the same text, character for character, and it exits
1 if any is not.

--basic compares Basic mode instead, and exits 1 if any RESULT differs:
the two write numbers differently (digits, separators, leading zero,
scientific style), and that is not counted; a different number is.  So is a case the
console crashed in or had its output cut short, whatever it showed.

Apple's is driven through its window (tools/applecalc.py; about 25
minutes for these cases), ours through the console target.  Results
are kept in build/apple/{apple,gscalc}.json.  Only keys both understand
are used: digits, + - * / . = and Escape before each case.
"""
import json
import sys
from decimal import Decimal as D, getcontext, Context, ROUND_HALF_UP, ROUND_HALF_DOWN
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tools")]
getcontext().prec = 60
OUT = ROOT / "build" / "apple"
# tests/test_console.py --seed 1 --n 4000: the cases it fails, all exact
# decimal ties at the ninth digit
TIES = (419,476,536,679,723,742,778,1322,1374,1723,2520,2557,2693,2803,3090,3336,3351,3489,3538,3909,3928)


def tie_cases(seed=1, n=4000):
    """The 21 seed-1 failures, re-keyed for a calculator with no
    precedence and no +/- key: the one product term first, any other
    product typed as its exact value, a negated number subtracted.
    -> [(index, original keys, immediate-execution keys, exact value)]"""
    import test_console as t
    idx = TIES
    cases = t.basic_cases(seed, n)
    out = []
    for i in idx:
        keys, text, r, exact, big, _ = cases[i]
        # terms: sign, [factors]
        terms, cur, sign, num = [], [], 1, ''
        def endnum():
            nonlocal num, sign
            if num:
                v = num
                if v.endswith('n'):
                    v = v[:-1]; sign = -sign
                cur.append(D(v)); num = ''
        s = 1
        for ch in keys:
            if ch in '+-':
                endnum(); terms.append((sign * s, cur)); cur = []; sign = 1; s = 1 if ch == '+' else -1
            elif ch in '*/':
                endnum(); cur.append(ch)
            else:
                num += ch
        endnum(); terms.append((sign * s, cur))
        def val(f):
            v = f[0]
            for k in range(1, len(f), 2):
                v = v * f[k + 1] if f[k] == '*' else v / f[k + 1]
            return v
        prods = [tm for tm in terms if len(tm[1]) > 1]
        first = prods[0] if prods else next((tm for tm in terms if tm[0] > 0), terms[0])
        rest = [tm for tm in terms if tm is not first]
        def lit(v): return format(v.normalize(), 'f')
        k = ('0-' if first[0] < 0 else '') + ''.join(x if isinstance(x, str) else lit(x) for x in first[1])
        total = first[0] * val(first[1])
        for sg, f in rest:
            v = val(f); total += sg * v
            k += ('+' if sg > 0 else '-') + lit(v)
        assert total == r, (keys, total, r)
        out.append((i, keys, k + '=', r))
    return out

GROUPS = {
 'precedence': ['2+3*4=', '2*3+4=', '10-2*3=', '8/2/2=', '2+3*4-5/5='],
 'digits': ['1/3=', '2/3=', '100/3=', '200/3=', '1000000/3=', '2000000000/3=', '20000000000/3=', '1/7=', '22/7=',
            '1/3*3=', '1/49*49=', '0.1+0.2=', '1-0.9=', '10/4=', '5=', '.5=', '0.50=', '00012=', '0-5=', '0-1/3='],
 'entry': ['123456789', '1234567890', '12345678901234567890', '1.2345678901234567890', '0.000000000000001234', '1..2', '1.2.3=', '0000', '.', '..5=',
           '1234567890123456789=', '12345678901234567890123='],
 'notation': ['99999*99999=', '999999*999999=', '9999999999*10=', '9999999999+1=', '999999999+1=', '99999999+1=', '123456789*10=', '123456789*100=', '123456789*1000=',
              '1/1000=', '1/10000000=', '1/100000000=', '1/1000000000=', '1/10000000000=', '1/100000000000=', '1/3/1000=', '1/3/1000000=', '1/3/1000000000=', '1/3/100000000000=',
              '1234567=', '1234567.5*1000000=', '1000000*1000='],
 'errors': ['1/0=', '0/0=', '0-1/0=', '1/0=+1=', '1/0=5+1=', '1/0=*0=', '0/0=+1=', '1/0=1/0=', '1/0+5='],
 'overflow': ['9999999999*=*=*=*=*=*=*=*=*=*=*=', '1/9999999999=*=*=*=*=*=*=*=*=*=*=*='],
 'chain': ['2+3===', '2*3===', '10-1===', '100/2===', '5===', '2+=', '2+==', '2*=', '2*==', '5-=', '8/=', '8/==', '2+3=*4=', '2+3=4=', '2+3=4+1=',
           '2+*3=', '2+-3=', '2*-3=', '2--3=', '2+3+=', '2*3*=', '7+=3=', '3=+2=', '2+3=5==', '-5+2=', '-5=', '2*3-=', '+5=', '*5=', '/5=', '=', '5+', '5+2'],
 'ties at 10 digits': ['1234567890.5=', '1234567891.5=', '1234567892.5=', '1234567893.5=', '123456789.05=', '1.0000000005=', '1.0000000015=', '1.0000000025=',
                       '12345678905=', '12345678915=', '12345678925=', '2.5+1234567890=', '0.5+1234567891='],
 'ties at 9 digits': ['123456788.5=', '123456789.5=', '123456790.5=', '12345678.25=', '12345678.75=', '1.000000005=', '1.000000015=', '1.000000025='],
 'precision': ['100000000*100000000+1-9999999999999999=', '4294967296*4194304+1-18014398509481984=', '4294967296*4294967296+1-18446744073709551615=',
               '4294967296*4294967296+2-18446744073709551615=', '1/3*3-1=', '2/3*3-2=', '1/3+1/3='],
}


def apple_side():
    from applecalc import AppleCalc
    a, out = AppleCalc(settle=0.8), {}
    try:
        for ks in GROUPS.values():
            for k in ks:
                out[k] = a.steps(k)
                print("apple", repr(k), out[k][-1], flush=True)
        for i, orig, k, r in tie_cases():
            out[k] = [a.run(k)]
            print("apple", repr(k), out[k], flush=True)
    finally:
        a.close()
    (OUT / "apple.json").write_text(json.dumps(out, indent=0))


# saved in a display's place when the console crashed or its output was cut
CRASHED, CUT = "(the console crashed)", "(the console's output was cut short)"


def collect(c):
    """Every case on the ConsoleCalc `c` (already reset) -> what is
    saved: for each case its displays, the digits each had room for,
    and whether the console crashed or had its output cut short in any
    of them ("flags:").  A display read after a crash is not a result
    and is not saved: CRASHED or CUT stands in its place, so that
    nothing downstream can compare it."""
    out = {}

    def shown(*rs):
        """The display of rs[0], unless a vector among rs crashed or was
        cut: then what happened, never the text it left behind."""
        if any(r.crashed for r in rs):
            return CRASHED
        return CUT if any(r.cut for r in rs) else rs[0].display
    keys = [k for ks in GROUPS.values() for k in ks]
    it = iter(c.run([k[:i + 1] for k in keys for i in range(len(k))], prefix="\x1b\x1b"))
    for k in keys:                      # (the display, and the digits it had room for)
        rs = [next(it) for _ in k]
        out[k], out["digits:" + k] = [shown(r) for r in rs], [r.digits for r in rs]
        out["flags:" + k] = [bool(r.crashed) for r in rs], [bool(r.cut) for r in rs]
    ties = tie_cases()
    for (i, orig, k, r), ra, rb in zip(ties, c.run([t[2] for t in ties], prefix="\x1b\x1b"),
                                       c.run([t[1] + "=" for t in ties], prefix="\x1b\x1b")):
        out[k], out["orig:" + k], out["digits:" + k] = [shown(ra, rb)], [shown(rb)], [ra.digits]
        out["flags:" + k] = [bool(ra.crashed or rb.crashed)], [bool(ra.cut or rb.cut)]
    return out


def gscalc_side():
    from harness.calctest import ConsoleCalc, WIDTHS
    c = ConsoleCalc()
    try:
        if WIDTHS.exists():
            c.use_widths(WIDTHS.read_bytes())
        c.reset("Basic")
        out = collect(c)
    finally:
        c.close()
    (OUT / "gscalc.json").write_text(json.dumps(out, indent=0))


def flagged(g, k):
    """Did the console crash, or have its output cut, anywhere in case k?"""
    crashed, cut = g["flags:" + k]
    return any(crashed) or any(cut) or any(x in (CRASHED, CUT) for x in g[k])


def classic_collect(c):
    """Every case on the ConsoleCalc `c` (already in Classic) -> what is
    saved: the display after every key, and the console's crash and cut
    flags for the case."""
    out = {}
    keys = [k for ks in GROUPS.values() for k in ks] + [t[2] for t in tie_cases()]
    for k, r in zip(keys, c.run(keys, prefix="\x1b", steps=True)):
        # (a crashed or cut vector's displays are not results: not saved)
        out[k] = [CRASHED] if r.crashed else [CUT] if r.cut else r.steps
        out["flags:" + k] = [bool(r.crashed)], [bool(r.cut)]
    return out


def classic_side():
    from harness.calctest import ConsoleCalc
    c = ConsoleCalc()
    try:
        c.reset("Classic")
        out = classic_collect(c)
    finally:
        c.close()
    (OUT / "classic.json").write_text(json.dumps(out, indent=0))


def classic_table(verbose=True, a=None, g=None):
    """Print Apple's display and Classic's after every key.  -> the
    cases where any differs, and those the console crashed in or cut
    short, whatever it showed."""
    a = json.loads((OUT / "apple.json").read_text()) if a is None else a
    g = json.loads((OUT / "classic.json").read_text()) if g is None else g
    if not any(key.startswith("flags:") for key in g):
        sys.exit("build/apple/classic.json is from before the console's crash flags were kept: "
                 "run with --ours once")
    differ, shown = [], 0
    groups = dict(GROUPS)
    groups["the seed-1 ties"] = [t[2] for t in tie_cases()]
    for grp, ks in groups.items():
        if verbose:
            print("##", grp)
        for k in ks:
            A, G = a[k], g[k]
            if len(A) == 1 and len(k) > 1:    # (Apple's was read at the end only)
                G = G[-1:]
            shown += len(A)
            bad, dead = A != G, flagged(g, k)
            if bad or dead:
                differ.append(k)
            if verbose:
                print(f"  {'CRASHED ' if dead else 'DIFFERS ' if bad else '        '}{k!r}: apple {A[-1]!r} | classic {G[-1]!r}"
                      + (f"\n      apple   {A}\n      classic {G}" if bad else ""))
    print(f"{sum(map(len, groups.values()))} cases, {shown} displays compared as text: "
          f"{len(differ)} case(s) differ or crashed on the console ({sum(flagged(g, k) for k in differ)})")
    for k in differ:
        print("   ", repr(k))
    return differ


def value(shown):
    """A display, either calculator's -> what it says: a Decimal,
    "Infinity", "Not a number", or None for something else."""
    t = shown.strip().replace(",", "")
    if t in ("Infinity", "Not a number"):
        return t
    try:
        return D(t.replace("e+", "e"))
    except Exception:
        return None


APPLE_DIGITS = 10                 # significant digits Apple's display has


def same_result(apple, ours, n=9):
    """Do the two displays show the same number?  `n` is how many
    significant digits ours had room for (Basic: nine, or fewer when
    the number was too wide).

    Both drop trailing zeros, so a display of few digits is not a
    rough one: Apple's "5." is 5.000000000, exact to its ten digits,
    and "4.6" from ours is not the same result.  The precision is the
    display's (ten for Apple's, n for ours), never the count of digits
    that happen to be written.  Ours is right if it is Apple's ten
    digits rounded to n; where those ten leave the nth digit a tie,
    either way.  (Rounded, not "within half a unit": the unit changes
    at a power of ten, and 999,999,999 is not 1000000001 at nine
    digits, which is 1e9.)"""
    va, vg = value(apple), value(ours)
    if isinstance(va, str) or isinstance(vg, str) or va is None or vg is None:
        return va == vg
    if va == 0 or vg == 0 or n >= APPLE_DIGITS:
        return va == vg             # (at ten digits or more, ours must be Apple's exactly)
    # (no shortcut for equal values: ten digits on a display with room
    # for nine is not what that display can have shown)
    return vg in (Context(prec=n, rounding=ROUND_HALF_UP).plus(va),
                  Context(prec=n, rounding=ROUND_HALF_DOWN).plus(va))


def fake_args(argv):
    """--fake KEYS DISPLAY from the command line -> [keys, display], or
    None if either is missing: KEYS must be one of the cases, and
    DISPLAY something a calculator can show.  A display may be negative
    ("-4.6"), so a leading "-" is not what tells an option from it:
    "-q" is no number, and is not taken for one."""
    two = argv[argv.index("--fake") + 1:][:2]
    if len(two) != 2 or two[0] not in [k for ks in GROUPS.values() for k in ks]:
        return None
    return two if value(two[1]) is not None else None


def selftest():
    """same_result on displays with and without trailing zeros.  -> failures."""
    cases = [(" 5.", "5", 9, True),
             (" 5.", "4.6", 9, False),              # (once taken for the same, as "one digit")
             (" 5.", "5.000001", 9, False),
             (" 2.5", "2.4", 9, False),
             (" 100.", "99", 9, False),
             (" .3333333333", "0.333333333", 9, True),
             (" .3333333333", "0.33333", 9, False),   # ours had room for nine
             (" .3333333333", "0.33333", 5, True),    # ...unless it had room for five only
             (" .6666666667", "0.666666667", 9, True),
             (" .6666666667", "0.666666666", 9, False),
             (" 1234567890.", "1.23456789e9", 9, True),
             (" 1234567895.", "1.23456789e9", 9, True),   # a tie in Apple's ten digits:
             (" 1234567895.", "1.2345679e9", 9, True),    # either neighbour
             (" 9999999999.", "1e10", 9, True),
             (" 1000000001.", "999,999,999", 9, False),   # (at a power of ten: Apple's is 1e9
             (" 1000000001.", "1,000,000,000", 9, True),  # at nine digits, and only that)
             (" 1000000001.", "1e9", 9, True),
             (" 999999999.9", "999,999,999", 9, False),
             (" 999999999.9", "1e9", 9, True),
             (" 999999999.5", "999,999,999", 9, True),    # a tie just under it: either
             (" 999999999.5", "1e9", 9, True),
             (" 999999999.6", "999,999,999", 9, False),
             (" 999999999.4", "999,999,999", 9, True),
             (" 999999999.4", "1e9", 9, False),
             (" 1000000005.", "1.00000001e9", 9, True),   # a tie above the power of ten
             (" 1000000005.", "1e9", 9, True),
             (" 1000000015.", "1e9", 9, False),
             ("-1000000001.", "-999,999,999", 9, False),
             (" 1.000000000e+10", "1e10", 9, True),
             (" 1.000000000e+10", "9e9", 9, False),
             (" 0.", "0", 9, True), (" 0.", "0.000000001", 9, False),
             ("Infinity", "Not a number", 9, False), ("Not a number", "Not a number", 9, True),
             ("-5.", "5", 9, False),
             (" 1000000001.", "1000000001", 9, False),    # equal, but not nine digits: ours
             (" 1000000001.", "1,000,000,001", 9, False),  # can't have shown it with room for nine
             (" 1000000001.", "1000000001", 10, True),
             (" 1234567890.", "1234567890", 9, True),      # (nine digits and a zero: 1.23456789e9)
             (" 123456789.", "123,456,789", 9, True),
             (" 12345.", "12,345", 3, False), (" 12345.", "12,300", 3, True),
             ("-5.", "-4.6", 9, False), ("-5.", "-5", 9, True)]
    bad = [f"same_result({a!r}, {g!r}, {n}) is {not want}, want {want}"
           for a, g, n, want in cases if same_result(a, g, n) != want]
    bad += selftest_flags()
    for argv, want in ((["--fake", "0-5=", "-4.6"], ["0-5=", "-4.6"]),   # a negative display
                       (["--fake", "5=", "4.6", "-q"], ["5=", "4.6"]),
                       (["--fake"], None), (["--fake", "5="], None),
                       (["--fake", "-q", "5="], None),                 # (not a case: usage)
                       (["--fake", "nonsense=", "1"], None),
                       (["--fake", "123456789", "-q"], None),          # (an option is not a display)
                       (["--fake", "5=", "--reuse"], None),
                       (["--fake", "5=", "-"], None), (["--fake", "5=", ""], None),
                       (["--fake", "5=", "-4.6", "-q"], ["5=", "-4.6"]),
                       (["--fake", "5=", "-.5"], ["5=", "-.5"]),
                       (["--fake", "1/0=", "Not a number"], ["1/0=", "Not a number"])):
        if fake_args(argv) != want:
            bad.append(f"fake_args({argv}) is {fake_args(argv)}, want {want}")
    return bad


def selftest_flags():
    """A crash or a cut on the console must be saved, and must count as
    a difference though the displays agree.  -> failures."""
    from harness.calctest import fake_calc
    import io
    from contextlib import redirect_stdout
    bad = []
    first = next(iter(GROUPS.values()))[0]
    tie = tie_cases()[0][2]
    clean = collect(fake_calc())
    if any(flagged(clean, k[6:]) for k in clean if k.startswith("flags:")):
        bad.append("a clean run was saved with a flag set")
    a = {k: v for k, v in clean.items() if ":" not in k}      # (an Apple that agrees throughout)
    for what, fail, key in (("a crash in the first case", {0: "crash"}, first),
                            ("a cut in the first case", {0: "cut"}, first),
                            ("a crash in a tie", {1: "crash"}, tie),
                            ("a crash in a tie's original", {2: "crash"}, tie)):
        g = json.loads(json.dumps(collect(fake_calc(fail))))  # (as it comes back from the file)
        if not flagged(g, key):
            bad.append(f"{what}: not saved")
        if not any(x in (CRASHED, CUT) for x in g[key]) or "0" in [x for x in g[key] if x in (CRASHED, CUT)]:
            bad.append(f"{what}: the flagged result's display was saved as a result: {g[key]}")
        g2 = dict(g)
        g2["flags:" + key] = [[False] * len(g[key])] * 2      # (even with the flags lost,
        with redirect_stdout(io.StringIO()):                  # the stand-in text can't agree)
            if key not in table(False, None, a, g2):
                bad.append(f"{what}: with its flags lost, the case passed")
        with redirect_stdout(io.StringIO()):
            differ = table(False, None, a, g)
        if differ != [key]:
            bad.append(f"{what}, the displays agreeing: differences {differ}, want {[key]}")
    with redirect_stdout(io.StringIO()):
        if table(False, None, a, json.loads(json.dumps(clean))):
            bad.append("a clean run that agrees was counted as differing")
    # Classic's: one run() call, a vector to a case; fake_calc flags the first
    for how in ("crash", "cut"):
        g = json.loads(json.dumps(classic_collect(fake_calc({0: how}))))
        if g[first] not in ([CRASHED], [CUT]):
            bad.append(f"Classic, a {how}: the flagged displays were saved: {g[first]}")
        a = {k: v for k, v in g.items() if ":" not in k}
        a[first] = []                                         # (what the stand-in "showed")
        with redirect_stdout(io.StringIO()):
            differ = classic_table(False, a, g)
        if differ != [first]:
            bad.append(f"Classic, a {how} in the first case, the displays agreeing: differences {differ}")
    g = json.loads(json.dumps(classic_collect(fake_calc())))
    with redirect_stdout(io.StringIO()):
        if classic_table(False, {k: v for k, v in g.items() if ":" not in k}, g):
            bad.append("Classic: a clean run that agrees was counted as differing")
    return bad


def table(verbose=True, fake=None, a=None, g=None):
    """Print the comparison.  -> the cases whose RESULTS differ (not
    just how they are written), and those the console crashed in or cut
    short, whatever it showed."""
    a = json.loads((OUT / "apple.json").read_text()) if a is None else a
    g = json.loads((OUT / "gscalc.json").read_text()) if g is None else g
    if fake:                                # (--fake KEYS DISPLAY: ours, as if it had shown that)
        k, shown = fake
        g[k] = g[k][:-1] + [shown]
    if not any(key.startswith("digits:") for key in g) or not any(key.startswith("flags:") for key in g):
        sys.exit("build/apple/gscalc.json is from before the digit counts and the console's crash "
                 "flags were kept: run with --ours once")
    differ = []
    for grp, ks in GROUPS.items():
        if verbose:
            print("##", grp)
        for k in ks:
            A, G = a[k], g[k]
            # entry of more digits than ours takes is a display matter,
            # and what follows from it is not a result to compare
            fair = grp != "entry" and not any(len(n) > 9 for n in
                                              "".join(c if c.isdigit() else " " for c in k).split())
            N = g["digits:" + k]
            steps = [(x, y) for ch, x, y in zip(k, A, G) if ch in "+-*/="]
            bad = fair and not all(same_result(x, y, n) for ch, x, y, n in zip(k, A, G, N) if ch in "+-*/=")
            dead = flagged(g, k)        # (counted even where the entry is not compared)
            if bad or dead:
                differ.append(k)
            if verbose:
                if len(k) > 22 or grp == "entry" or grp.startswith("ties"):
                    line = f"apple {A[-1]!r} | gscalc {G[-1]!r}"
                else:                       # (the display after each operator and =)
                    line = f"apple {[x for x, _ in steps]} | gscalc {[y for _, y in steps]}"
                print(f"  {'CRASHED ' if dead else 'DIFFERS ' if bad else '        '}{k!r}: {line}"
                      + ("" if fair else "   (not compared: entry length)"))
    if verbose:
        print("## the seed-1 ties")
    for i, orig, k, r in tie_cases():
        bad = not same_result(a[k][0], g[k][0], g["digits:" + k][0])
        dead = flagged(g, k)
        if bad or dead:
            differ.append(k)
        if verbose:
            print(f"  {'CRASHED ' if dead else 'DIFFERS ' if bad else '        '}#{i} {k!r} exact {r}: apple {a[k][0]!r} | "
                  f"gscalc {g[k][0]!r}")
    print(f"{len(differ)} case(s) where the result differs, beyond how it is written, or the "
          f"console crashed or was cut short ({sum(flagged(g, k) for k in differ)})")
    for k in differ:
        print("   ", repr(k))
    return differ


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    bad = selftest()
    for line in bad:
        print("SELF-TEST FAILED:", line)
    if bad or "--selftest" in sys.argv:
        print(f"self-test: {len(bad)} failure(s)")
        sys.exit(1 if bad else 0)
    basic = "--basic" in sys.argv
    fake = None
    if "--fake" in sys.argv:
        fake = fake_args(sys.argv)
        if fake is None:                    # (never fall through to a 25-minute run)
            print("usage: applecalc_cases.py --fake KEYS DISPLAY   (for example: --fake 5= 4.6; "
                  "KEYS must be one of the cases)", file=sys.stderr)
            sys.exit(2)
        if not basic:                       # (Classic is compared as text: nothing to fake)
            print("--fake goes with --basic", file=sys.stderr)
            sys.exit(2)
    if "--reuse" not in sys.argv and not fake:
        gscalc_side() if basic else classic_side()
        if "--ours" not in sys.argv:        # (Apple's doesn't change: its results can be kept)
            apple_side()
    if basic:
        sys.exit(1 if table("-q" not in sys.argv, fake) else 0)
    sys.exit(1 if classic_table("-q" not in sys.argv) else 0)
