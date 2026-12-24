#!/usr/bin/env python3
"""The console test target (build/CalcTest: the NDA's engine with no
window, under gstest's guest test runner; see test/, harness/calctest.py
and requirements-test.txt).

    python3 tests/test_console.py [--seed N] [--n N] [-k table|basic|classic] [--own-digits] [-v]
    python3 tests/test_console.py --selftest    # its own crash checks, on a stand-in machine

  table  the tests assembled into CalcTest, through the runner's test
         table; two of them fail and crash on purpose, and are expected
         to be reported that way
  basic  tests/test_fuzz.py's "basic" generator, with the same seeds
         and the same acceptance rules (tests/ref.py), a few thousand
         cases to a batch instead of a key at a time
  classic  Classic mode against Apple's Calculator: the key sequences
         measured from Apple's (tests/classic_apple.json), a fuzz of
         random sequences against the reference model of it
         (tests/classic_ref.py), the display compared after every key;
         and going into and out of the mode

The display is fitted by the NDA's display-font widths when
tests/fidelity.py has saved them (build/dyntab.bin), which is what the
window shows on a full install; otherwise, or with --own-digits, by the
built-in digits', as the NDA does without the Font Manager.

Needs `pip install -r requirements-test.txt` and `python3 build.py
--console` first.  The mouse is not used, so MOUSEEVENT (in GSSquared from
8088fa7b) is not needed.
"""
import random
import sys
import time
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import ref                                              # noqa: E402
from harness.calctest import (ConsoleCalc, CMD, MODES, WIDTHS, Step, VectorFailed,   # noqa: E402
                              dead_key_fault, fake_calc)

REL = D("5e-18")
ESC = "\x1b"
FLAGS = ("Entering", "JustOp", "EqDone", "ErrFlag", "RPNOn", "SepOn", "TapeOn", "Second",
         "RadMode", "MemFlag", "HaveX", "Closed", "WasClosed", "PctFlag", "PctPend")
# What each assembled test must come back as: its outcome, and the kinds
# of its failures.  Any test not named here must pass.
EXPECT = {"runner.fails-on-purpose": ("fail", ["AssertEqW", "AssertStr", "AssertMem"]),
          "runner.crashes-on-purpose": ("crash", ["crash"])}
PASS = ("pass", [])
# What Programmer may show, base by base (tests/common.py has the same for the window)
import re                                               # noqa: E402
INT_RE = {10: re.compile(r"^-?(\d{1,3}(,\d{3})+|\d+)$"),
          16: re.compile(r"^[0-9A-F]{1,4}( [0-9A-F]{4})*$|^[0-9A-F]+$"),
          8: re.compile(r"^[0-7]+$")}


def table(c, verbose):
    """The assembled tests.  -> how many did not come back as they
    should.  A test is as it should be when it ran and ended the way
    EXPECT says: one that was not run (a hang before it), or whose
    result was lost, is not, though it has no failures to show.  And
    every test in the program's table must be among the results."""
    results = c.run_.run_tests()
    bad = 0
    for t in results:
        kinds = [f.kind for f in t.failures]
        ok = (t.outcome, kinds) == EXPECT.get(t.name, PASS)
        if not ok or verbose:
            print(f"{'ok  ' if ok else 'FAIL'} table {t.name}: {t.outcome}"
                  + ("".join(f"; {f}" for f in t.failures)), flush=True)
        bad += not ok
    missing = [n for n in c.run_.names if n not in {t.name for t in results}]
    for n in missing:
        print(f"FAIL table {n}: no result", flush=True)
    return bad + len(missing)


def invariants(r):
    """tests/common.Calc.invariants, for what a console run has: all
    but the window's place on the screen."""
    import re
    bad, w = [], r.word

    def need(cond, what):
        if not cond:
            bad.append(what)
    mode, base = w("Mode"), w("Base")
    need(mode < 3, f"Mode {mode}")
    need(base in (8, 10, 16), f"Base {base}")
    for f in FLAGS:
        need(w(f) in (0, 1), f"{f} = {w(f)}")
    need(w("InEquals") == 0, "InEquals left set")
    need(w("NoSep") == 0, "NoSep left set")
    vsp, osp, ppsp = w("VSP"), w("OSP"), w("PPSP")
    need(vsp % 10 == 0 and vsp <= 240, f"VSP {vsp}")
    need(osp % 2 == 0 and osp <= 48, f"OSP {osp}")
    need(ppsp % 2 == 0 and ppsp <= osp, f"PPSP {ppsp} (OSP {osp})")
    need(w("ExprLen") <= 159, f"ExprLen {w('ExprLen')}")
    need(w("OperLen") <= 159, f"OperLen {w('OperLen')}")
    need(w("EntLen") <= 30, f"EntLen {w('EntLen')}")
    need(w("EntExpLen") <= 4, f"EntExpLen {w('EntExpLen')}")
    need(w("TapeHead") < 24 and w("TapeCount") <= 24, "tape ring")
    if w("RPNOn"):
        need(vsp == 0 and osp == 0, "RPN with pending algebraic stacks")
    d, err = r.display, w("ErrFlag")
    need((d == "Not a number") == bool(err), f"display {d!r} with ErrFlag {err}")
    if not err and mode != 2:
        pat = (r"^-?(\d{1,3}(,\d{3})+|\d+)(\.\d*)?(e-?\d{0,4})?$" if w("Entering")
               else r"^-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?(e-?\d{1,4})?$")
        need(bool(re.match(pat, d)), f"display {d!r}")
        need(int.from_bytes(r.raw("XReg")[8:], "little") & 0x7FFF != 0x7FFF,
             "X is NaN/infinite without the error state")
    if not err and mode == 2:
        need(bool(INT_RE.get(base, INT_RE[10]).match(d)), f"display {d!r} in base {base}")
        need(int.from_bytes(r.raw("XReg")[8:], "little") == 0, "Programmer X has a high word")
    need(w("DispClip") == 0, f"display {d!r} drawn clipped")
    need(not r.crashed and not r.cut, "the vector crashed or its output was cut")
    return bad


def tape_toggle(c, what):
    """Command-T, as a vector of its own.  Nobody reads what it leaves,
    so its crash and cut flags are checked here: a BRK in the last
    toggle of a section is a failure of that section.  -> failures."""
    try:
        c.run([CMD + "t"], check=True)
    except VectorFailed as e:
        print(f"FAIL {what}: the tape toggle: {e}", flush=True)
        return 1
    return 0


def basic_cases(seed, n):
    """What tests/test_fuzz.py run_float(sci=False) generates for `seed`:
    the same generator, the same random stream, the same rejections."""
    from test_fuzz import gen_basic, Unstable, binary_value
    rng = random.Random(f"{seed}/basic")
    out = []
    for _ in range(n):
        while True:
            tree, keys, text = gen_basic(rng)
            st = {"big": D(0)}
            try:
                r, exact = tree.ev(st)
            except ref.NaN:
                r, exact = None, False
            except Unstable:
                continue
            if len(keys) < 150:
                break
        out.append((keys, text, r, exact, st["big"], binary_value(tree)))
    return out


def check_basic(case, res):
    """run_float's acceptance, for one case: ref.result_ok for the
    display and for the tape's result alike (the binary value where it
    is modelled, the decimal reference only where it isn't).
    -> (ok, why, shown)."""
    keys, text, r, exact, big, xv = case
    shown, nd = res.display, res.digits
    slack = D(0) if exact else big * REL
    ok, reason = ref.result_ok(shown, r, xv, nd, 9, slack)
    why = [] if ok else [reason]
    if not ref.expect_error(r, xv) and text is not None and len(text) < 150:
        if res.expr != text + " =":
            ok = False
            why.append(f"expression line {res.expr!r} (want {text + ' ='!r})")
        tape = res.tape_new()                            # (this vector's lines, and no other's)
        want_tape = text + " =" if len(text) + 2 < 32 else "..." + (text + " =")[-28:]
        line = tape[-1][2:] if tape and tape[-1].startswith("= ") else ""
        if tape[-2:-1] != [want_tape] or not ref.result_ok(line, r, xv, 9, 9, slack)[0]:
            ok = False
            why.append(f"tape {tape[-2:]!r} (want {want_tape!r} and the result)")
    bad = invariants(res)
    # every key must have been taken, but Basic's dead "e" (harness/calctest.py, Step)
    fault = dead_key_fault([Step(keys + "=", prefix=ESC + ESC, stop_on_error=True, dead="e")],
                           [(res.typed, res.dead)], res.declined)
    if fault:
        bad = bad + [fault]
    return ok and not bad, why + bad, shown


# Where the decimal answer and the binary value part, and which the
# calculator must show:
#   seed 1's case 3045: extended holds 508127377.5 exactly, to even (up);
#   the same, one lower: exactly, to even (down);
#   seed 4's case 2163: -398691900.5 in decimal, 2^-35 below it in
#   extended after the multiplication is rounded: away from even;
#   1e20+1-1e20: 1 in decimal, 0 in extended (1e20+1 rounds back to 1e20).
# (keys, decimal value, the right display, the wrong one a decimal rule would take)
TIES = [("5941060n+129*3985010+2147.5", D("508127377.5"), "508,127,378", "508,127,377"),
        ("5941061n+129*3985010+2147.5", D("508127376.5"), "508,127,376", "508,127,377"),
        ("4564.3+10549200*37.794n", D("-398691900.5"), "-398,691,901", "-398,691,900"),
        ("100000000*100000000*10000+1-100000000*100000000*10000", D(1), "0", "1"),
        ("100000000*100000000*10000-1-100000000*100000000*10000+123456785", D("123456784"),
         "123,456,785", "123,456,784")]
# The last of them with room for eight digits only: a tie, to even.
NARROW = (8, "1.2345678e8", "1.2345679e8")
# Basic has no EE: "e" is a dead key there, so the generator's "4en7" (4e-7 in
# Scientific) is 4, nothing, minus, 7.  Seed 7's case 540.
DEAD_E = (7, 540, "210084+4en7-6172.8", "203,864.2", "210084+-47-6172.8 =")


def tree_of(keys):
    """A Basic key string (numbers, a trailing n for minus, + - * /) as
    test_fuzz's tree, by precedence, left to right."""
    import re
    from test_fuzz import Num, Bin
    toks = re.findall(r"[0-9.]+n?|[-+*/]", keys)
    num = lambda t: Num(-D(t[:-1]) if t.endswith("n") else D(t))
    out, pend = [num(toks[0])], []
    for op, t in zip(toks[1::2], toks[2::2]):
        if op in "*/":
            out[-1] = Bin("x" if op == "*" else "/", out[-1], num(t))
        else:
            pend.append(op)
            out.append(num(t))
    tree = out[0]
    for op, t in zip(pend, out[1:]):
        tree = Bin(op, tree, t)
    return tree


def with_tape_result(res, text):
    """A copy of `res` whose tape has `text` for its last result."""
    import copy
    out = copy.copy(res)
    buf = bytearray(res.raw("TapeBuf"))
    at = 32 * ((res.word("TapeHead") - 1) % 24)
    buf[at:at + 32] = ("= " + text).encode().ljust(32, b"\0")
    out._p = dict(res._p, TapeBuf=bytes(buf))
    return out


def ties(c, verbose):
    """The binary model itself (tests/ref.py), and that the acceptance
    used for the fuzz takes only what the binary value rounds to: the
    calculator's real result must pass, and must fail with the other
    answer on its display, and again with the other answer as its
    tape's result, the display being right.  -> failures."""
    import copy
    from test_fuzz import binary_value
    bad = ref.x_selftest()
    for line in bad:
        print("FAIL ties:", line, flush=True)
    fails = len(bad)
    c.reset("Basic")                                     # (raises VectorFailed on a crash: see main)
    fails += tape_toggle(c, "ties")
    results = c.run([k + "=" for k, *_ in TIES], stop_on_error=True, tape=True, prefix=ESC + ESC)
    for (keys, r, right, other), res in zip(TIES, results):
        tree = tree_of(keys)
        got_r, exact = tree.ev({"big": D(0)})
        text = res.expr[:-2] if res.expr.endswith(" =") else None
        case = (keys, text, r, True, abs(r), binary_value(tree))
        ok, why, shown = check_basic(case, res)
        wrong = copy.copy(res)
        wrong._p = dict(res._p, DispStr=other.encode() + b"\0")
        ok2, why2, _ = check_basic(case, wrong)
        ok3, why3, _ = check_basic(case, with_tape_result(res, other))
        ok4 = check_basic(case, with_tape_result(res, right))[0]       # (the stand-in tape itself is sound)
        good = (got_r == r and exact and ok and shown == right and text is not None
                and not ok2 and any(w.startswith("format") for w in why2)
                and not ok3 and any(w.startswith("tape") for w in why3) and ok4)
        if not good or verbose:
            print(f"{'ok  ' if good else 'FAIL'} ties {keys + '='!r} = {got_r} in decimal: shows {shown!r} "
                  f"({'accepted' if ok else 'REFUSED: ' + '; '.join(why)}); {other!r} on the display is "
                  f"{'ACCEPTED' if ok2 else 'refused'}; {other!r} on the tape is "
                  f"{'ACCEPTED' if ok3 else 'refused'}", flush=True)
        fails += not good
    # the same rule with room for fewer digits: the last case, as if at eight
    nd, right, other = NARROW

    def narrowed(text):
        out = copy.copy(res)
        out._p = dict(res._p, DispStr=text.encode() + b"\0", DispN=nd.to_bytes(2, "little"))
        return out
    ok, why, _ = check_basic(case, narrowed(right))
    ok2, why2, _ = check_basic(case, narrowed(other))
    good = ok and not ok2 and any(w.startswith("format") for w in why2)
    if not good or verbose:
        print(f"{'ok  ' if good else 'FAIL'} ties the same at {nd} digits: {right!r} is "
              f"{'accepted' if ok else 'REFUSED: ' + '; '.join(why)}, {other!r} is "
              f"{'ACCEPTED' if ok2 else 'refused'}", flush=True)
    fails += not good
    # the dead "e": the generator's own case, and the calculator's answer to it
    seed, i, keys, right, expr = DEAD_E
    case = basic_cases(seed, i + 1)[i]
    res = c.run([keys + "="], stop_on_error=True, tape=True, prefix=ESC + ESC)[0]
    ok, why, shown = check_basic(case, res)
    good = case[0] == keys and ok and shown == right and res.expr == expr
    if not good or verbose:
        print(f"{'ok  ' if good else 'FAIL'} ties seed {seed} #{i} {case[0] + '='!r}: shows {shown!r}, "
              f"{res.expr!r} ({'accepted' if ok else 'REFUSED: ' + '; '.join(why)}); "
              f"want {right!r}, {expr!r}", flush=True)
    fails += not good
    # ...and a key the calculator does not take is a failure wherever the case did
    # not say it would be one: the same keys, with no dead "e" declared
    plain = dead_key_fault([Step(keys + "=", prefix=ESC + ESC, stop_on_error=True)],
                           [(res.typed, res.dead)], res.declined)
    try:
        c.run(["1e2="], check=True, prefix=ESC + ESC)
        refused = False
    except VectorFailed as e:
        if "did not take" not in str(e):                 # (a crash or a cut: main's to report)
            raise
        refused = True
    good = (res.dead == 1 and res.declined == [("e", False)] and plain is not None and refused
            and res.typed == len(keys) + 3)
    if not good or verbose:
        print(f"{'ok  ' if good else 'FAIL'} ties a key the key map declines: {res.dead} counted "
              f"in {keys + '='!r} (want 1); undeclared it is "
              f"{'a failure' if plain else 'PASSED'}; run(check=True) of '1e2=' "
              f"{'refused it' if refused else 'PASSED it'}", flush=True)
    fails += not good
    fails += tape_toggle(c, "ties")
    return fails


def basic(c, seed, n, verbose):
    """-> (failures, seconds in the emulator, batches)."""
    cases = basic_cases(seed, n)
    c.reset("Basic")
    fails = tape_toggle(c, "basic")                      # tape on: its lines are checked
    b0, t0 = getattr(c.run_, "batches", 0), time.monotonic()
    results = c.run([k + "=" for k, *_ in cases], stop_on_error=True, tape=True, prefix=ESC + ESC)
    secs, batches = time.monotonic() - t0, getattr(c.run_, "batches", b0) - b0
    for i, (case, res) in enumerate(zip(cases, results)):
        ok, why, shown = check_basic(case, res)
        if not ok or verbose:
            print(f"{'ok  ' if ok else 'FAIL'} basic #{i} {case[0] + '='!r} -> {shown!r} "
                  f"(reference {ref.want_text(case[2], case[5], res.digits)!r}) {'; '.join(why)}", flush=True)
        fails += not ok
    fails += tape_toggle(c, "basic")
    return fails, secs, batches


def selftest():
    """Every vector this file runs must have its crash and cut flags
    checked: the cases' by invariants(), the set-up and tape-toggle
    vectors' by run(check=True).  On a stand-in machine (calctest's
    fake_calc, which shows "0" for everything), a crash or a cut in any
    one run() call of a section must add to that section's failures, the
    last tape toggle's included.  -> failures."""
    import io
    from contextlib import redirect_stdout

    def run(section, fail):
        c, out = fake_calc(fail), io.StringIO()
        with redirect_stdout(out):
            try:
                got = section(c)
            except VectorFailed:                         # (reset's own check)
                got = "VectorFailed"
        return got, c.run_.calls, out.getvalue()
    said = "the vector crashed or its output was cut"    # (invariants(), on a case's vector)
    bad = []
    for name, section in (("basic", lambda c: basic(c, 1, 3, False)[0]), ("ties", lambda c: ties(c, False))):
        clean, calls, text = run(section, {})
        if said in text:
            bad.append(f"{name}: a clean run was reported as crashed")
        for i in range(calls):
            for how in ("crash", "cut"):
                got, _, text = run(section, {i: how})
                # a set-up vector: the section stops; a toggle: one more failure; a case
                # (wrong already, on a stand-in that shows "0"): the crash is among its reasons
                ok = got == "VectorFailed" or got > clean or said in text
                where = "the reset" if i == 0 else "the last tape toggle" if i == calls - 1 else f"run() call {i}"
                if not ok:
                    bad.append(f"{name}: a {how} in {where} left {got} failure(s), as with none ({clean}), "
                               f"and no word of it")
        last, _, _ = run(section, {calls - 1: "crash"})
        if last != clean + 1:
            bad.append(f"{name}: a crash in the last tape toggle: {last} failure(s), want {clean} + 1")
        print(f"self-test: {name}: {calls} run() calls; a crash or a cut in each in turn, the last tape "
              f"toggle included -> {'every one counted' if not any(b.startswith(name) for b in bad) else 'MISSED'}")
    # Classic's vectors all go through flagged_vectors (classic()'s run)
    for how in ("crash", "cut"):
        scripts = ["12=", "3="]
        got = flagged_vectors(scripts, fake_calc({0: how}).run(scripts))
        if len(got) != 1 or "'12='" not in got[0]:
            bad.append(f"classic: a {how} in the first of two vectors: {got}")
    if flagged_vectors(["12="], fake_calc().run(["12="])):
        bad.append("classic: a clean vector was reported")
    import inspect
    src = inspect.getsource(classic)
    if src.count("c.run(") != 1 or "flagged_vectors(scripts, results)" not in src:
        bad.append("classic: a vector is run without going through flagged_vectors")
    print(f"self-test: classic: every vector's flags go through one check -> "
          f"{'as it should be' if not any(b.startswith('classic') for b in bad) else 'MISSED'}")
    for line in bad:
        print("SELF-TEST FAILED:", line)
    return len(bad)


CLASSIC_MODES = [
    # (from this mode, these keys; then into this mode: the display there, and after "=")
    ("Basic", "12.5", "Classic", " 12.5", " 12.5"),              # the number goes along, as a result
    ("Basic", "2+3=", "Classic", " 5.", " 5."),
    ("Basic", "1/0=", "Classic", " 0.", " 0."),                  # an error leaves 0
    ("Basic", "0-7=", "Classic", "-7.", "-7."),
    ("Scientific", "2{x^y}100=", "Classic", " 1.267650600e+30", " 1.267650600e+30"),
    ("Programmer", "{HEX}ff", "Classic", " 255.", " 255."),
    ("Classic", "7.25", "Basic", "7.25", "7.25"),                # typed, or a result: what is shown
    ("Classic", "2+3=", "Basic", "5", "5"),
    ("Classic", "2+3*", "Basic", "5", "5"),                      # (the operator waiting is dropped)
    ("Classic", "1/0=", "Basic", "0", "0"),                      # Infinity and Not a number leave 0,
    ("Classic", "0/0=", "Basic", "0", "0"),                      # as an error does
    ("Classic", "0-1/0=", "Scientific", "0", "0"),
    ("Classic", "0-5*0=", "Basic", "0", "0"),                    # (-0)
    ("Classic", "0-2.75=", "Programmer", "-2", "-2"),
    ("Classic", "1/3=", "Scientific", "0.3333333333333333", "0.3333333333333333"),
    ("Classic", "5", "Classic", "5", " 5."),                     # (already there: nothing happens)
]
# keys Apple's Calculator hasn't: nothing may change, in the number or the settings
CLASSIC_DEAD = ["%", "n", "_", "\x7f", "\x08", "c", "C", "x", "X", "(", ")", "^", "!", "e", "E", "p",
                "&", "|", "~", "<", ">", "o", ":", ",", " ", CMD + "c", CMD + "v", CMD + "t",
                CMD + "r", CMD + ","]


def flagged_vectors(scripts, results):
    """-> a line for each vector that crashed or had its output cut."""
    return [f"vector {s!r} {'crashed' if r.crashed else 'had its output cut short'}"
            for s, r in zip(scripts, results) if r.crashed or r.cut]


def classic(c, seed, n, verbose):
    """-> failures.  Classic mode: Apple's measured sequences, the fuzz
    against the reference model, the mode changes, the dead keys."""
    import json
    import classic_ref
    fails = 0

    def report(ok, what):
        nonlocal fails
        fails += not ok
        if not ok or verbose:
            print(f"{'ok  ' if ok else 'FAIL'} classic {what}", flush=True)

    def run(scripts, **kw):
        """c.run, every vector's crash and cut flags checked: each one
        flagged is a failure, whatever else is made of its result."""
        results = c.run(scripts, **kw)
        for line in flagged_vectors(scripts, results):
            report(False, line)
        return results

    c.reset("Classic")
    apple = json.loads((ROOT / "tests" / "classic_apple.json").read_text())
    seqs = list(apple["steps"]) + list(apple["finals"])
    for keys, r in zip(seqs, run(seqs, prefix=ESC, steps=True)):
        want = apple["steps"].get(keys)
        ok = r.steps == want if want else r.steps[-1] == apple["finals"][keys]
        model = classic_ref.steps(keys)
        report(ok and r.steps == model, f"Apple's {keys!r}: {r.steps} (Apple's {want or apple['finals'][keys]!r}; "
               f"model {model if r.steps != model else 'agrees'})")
    print(f"classic: {len(seqs)} sequences measured from Apple's Calculator", flush=True)
    cases = classic_ref.classic_cases(seed, n)
    t0 = time.monotonic()
    results = run(cases, prefix=ESC, steps=True)
    secs = time.monotonic() - t0
    kinds = {}
    for i, (keys, r) in enumerate(zip(cases, results)):
        want = classic_ref.steps(keys)
        for s in want:
            k = "Infinity" if s == "Infinity" else "Not a number" if s == "Not a number" else \
                "scientific" if "e" in s else "plain"
            kinds[k] = kinds.get(k, 0) + 1
        at = next((j for j, (a, b) in enumerate(zip(r.steps, want)) if a != b), None)
        report(r.steps == want and r.word("ErrFlag") == 0,
               f"#{i} {keys!r}: " + ("as the model" if r.steps == want else
                                     f"key {at}: shows {r.steps[at:at + 1]}, model {want[at:at + 1]}"))
    print(f"classic: {n} random sequences, {sum(map(len, cases))} keys, every display checked "
          f"({', '.join(f'{v} {k}' for k, v in sorted(kinds.items()))}); {secs:.2f} s", flush=True)
    for src, keys, dst, shown, after in CLASSIC_MODES:
        c.reset(src)
        r = run([keys + "{Mode>" + dst + "}", "="])
        report(r[0].display == shown and r[1].display == after and r[1].word("ErrFlag") == 0
               and r[1].word("Mode") == MODES.index(dst),
               f"{src} {keys!r} -> {dst}: {r[0].display!r} then {r[1].display!r} "
               f"(want {shown!r}, {after!r})")
    c.reset("Classic")
    before = run(["12+3"])[0]
    state = ("Mode", "RPNOn", "SepOn", "TapeOn", "Second", "RadMode", "MemFlag", "Base", "TapeCount")
    for r, key in zip(run(CLASSIC_DEAD), CLASSIC_DEAD):
        report(r.display == "3" and all(r.word(s) == before.word(s) for s in state),
               f"dead key {key!r}: display {r.display!r}")
    r = run(["="])[0]
    report(r.display == " 15.", f"after the dead keys, 12+3= is {r.display!r}")
    # ...but "=" straight after one takes the display as typed, as Apple's does
    # (measured with these Command keys too): no repeat, no reciprocal
    for key in ("c", CMD + "t", CMD + "c", CMD + "v", CMD + "4"):
        r = run(["2+3=" + key + "=", "8/" + key + "=", "1/3=" + key + "=*3="], prefix=ESC)
        got = [x.display for x in r]
        report(got == [" 5.", " 1.", " .9999999999"], f"'=' after dead key {key!r}: {got}")
    c.reset("Basic")
    return fails


def main():
    arg = lambda name, default: (sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default)
    if "--selftest" in sys.argv:
        return 1 if selftest() else 0
    seed, n, flt = int(arg("--seed", 1)), int(arg("--n", 4000)), arg("-k", "")
    verbose = "-v" in sys.argv
    t0 = time.monotonic()
    c = ConsoleCalc()
    print(f"runner ready {c.run_.boot_seconds:.2f} s after launch", flush=True)
    if WIDTHS.exists() and "--own-digits" not in sys.argv:
        c.use_widths(WIDTHS.read_bytes())
        print("display fitted by the NDA's font widths (build/dyntab.bin)", flush=True)
    else:
        print("display fitted by the built-in digits' widths, as the NDA does with no Font "
              "Manager (run tests/fidelity.py once for the font's)", flush=True)
    fails = 0
    try:
        if flt in ("", "table"):
            f = table(c, verbose)
            print(f"table: {len(c.run_.names)} tests, {f} not as expected", flush=True)
            fails += f
        if flt in ("", "ties"):
            f = ties(c, verbose)
            print(f"ties: the binary model's own cases and {len(TIES)} cases where decimal and binary "
                  f"part, {f} failure(s)", flush=True)
            fails += f
        if flt in ("", "basic"):
            f, secs, batches = basic(c, seed, n, verbose)
            print(f"basic: {n} programs, {f} failure(s); {secs:.2f} s in {batches} batch(es), "
                  f"{1000 * secs / n:.2f} ms each", flush=True)
            fails += f
        if flt in ("", "classic"):
            f = classic(c, seed, n, verbose)
            print(f"classic: {f} failure(s)", flush=True)
            fails += f
    except VectorFailed as e:                            # (a set-up vector: the rest is void)
        print(f"FAIL set-up: {e}", flush=True)
        fails += 1
    finally:
        c.close()
    print(f"seed {seed}: {fails} failure(s), {time.monotonic() - t0:.1f} s in all")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
