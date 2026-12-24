#!/usr/bin/env python3
"""Differential fuzzing: random well-formed calculations typed into the
calculator and compared with an independent reference (tests/ref.py).

    python3 tests/test_fuzz.py [--seed N] [--n N] [-k basic|sci|prog|rpn|classic] [--shards N]
                               [--junit-xml FILE] [--digest] [--own-digits] [-v]
    python3 tests/test_fuzz.py --selftest     # the judges fail a wrong calculator (no machine)

Five generators, each seeded and repeatable:
  basic  chains of + - x / on decimal numbers (no brackets), by precedence
  sci    expression trees: + - x / ^, brackets, functions, signs
  prog   64-bit integer expressions in hex, decimal and octal: every
         binary and unary operator, by the calculator's precedence
  rpn    stack programs: Enter, operators, functions, swap, roll
  classic  Classic mode's key sequences (tests/classic_ref.py: numbers,
         operators, "=", Clr, and keys Apple's Calculator hasn't), the
         display after every key against that file's model of Apple's

They run on the console test target (build/CalcTest: the NDA's engine
with no window, under gstest; see harness/calctest.py): a generator's
whole run is one table of cases for gstest's batch API, a few thousand
to a batch, and `--shards N` deals it out to N machines.  A case is the
keys of one program and what must be so after each of its steps; it
starts by clearing, so it needs nothing of the case before it.  Before
the console target this file typed every key into the NDA's window; that the two
roads give the same answers is tests/fidelity.py's to show (-k NAME),
which runs these same cases down both.

Floating point: where tests/ref.py models the binary value the
calculator holds (numbers, + - x /, change of sign), the display and
the tape's result must be that value correctly rounded, and the decimal
reference has no say.  Elsewhere (functions, powers) the display must
be the decimal reference correctly rounded to the digits shown,
allowing a relative error of 5e-18 of the largest intermediate value.  Integers are always exact.  The expression line and
the tape are checked against the text of what was typed.

Needs `pip install -r requirements-test.txt` and `python3 build.py
--console`.
"""
import hashlib
import json
import random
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
REL = D("5e-18")


class Unstable(Exception):
    """Cancellation the reference can't judge: generate another."""


# ---- float expression trees --------------------------------------------
class Num:
    def __init__(self, v):
        self.v = D(v)

    prec = 9

    def keys(self):
        return keys_for(self.v)

    def text(self, n):
        return ref.fmt_float(self.v, n, sep=False)

    def ev(self, st):
        return self.v, True

    def xev(self):
        """The value as the calculator holds it (ref.py's binary model)."""
        return ref.x_num(self.v)


class Bin:
    PREC = {"+": 5, "-": 5, "x": 6, "/": 6, "^": 7}
    KEY = {"+": "+", "-": "-", "x": "*", "/": "/", "^": "^"}

    def __init__(self, op, a, b):
        self.op, self.a, self.b, self.prec = op, a, b, self.PREC[op]

    def _wrap(self, child, right):
        p = child.prec
        if isinstance(child, Num) and child.v < 0 and False:
            return True
        if p < self.prec:
            return True
        if p == self.prec:                               # same level: by associativity
            return (not right) if self.op == "^" else right
        return False

    def keys(self):
        a = "(" + self.a.keys() + ")" if self._wrap(self.a, False) else self.a.keys()
        b = "(" + self.b.keys() + ")" if self._wrap(self.b, True) else self.b.keys()
        return a + self.KEY[self.op] + b

    def text(self, n):
        a = "(" + self.a.text(n) + ")" if self._wrap(self.a, False) else self.a.text(n)
        b = "(" + self.b.text(n) + ")" if self._wrap(self.b, True) else self.b.text(n)
        return a + self.op + b

    def ev(self, st):
        (a, ea), (b, eb) = self.a.ev(st), self.b.ev(st)
        f = {"+": "+", "-": "-", "x": "x", "/": "/", "^": "x^y"}[self.op]
        r = ref.BINARY[f](a, b)
        exact = ea and eb and self.op in "+-x" and len(r.as_tuple().digits) <= 30
        if self.op in "+-" and r != 0 and not (ea and eb):
            if abs(r) < D("1e-6") * max(abs(a), abs(b)):
                raise Unstable
        if self.op in "+-" and r == 0 and not (ea and eb):
            raise Unstable
        st["big"] = max(st["big"], abs(a), abs(b), abs(r))
        return r, exact

    def xev(self):
        return ref.x_op(self.op, self.a.xev(), self.b.xev())      # ("^": Unmodelled)


class Un:
    prec = 9
    TEXT = {"sqrt": "sqrt(", "x^2": "sqr(", "1/x": "1/(", "x^3": "cube(", "+/-": "-("}

    def __init__(self, fn, a):
        self.fn, self.a = fn, a

    def keys(self):
        a = self.a.keys() if isinstance(self.a, Num) else "(" + self.a.keys() + ")"
        return a + ("{+/-}" if self.fn == "+/-" else "{fn:" + self.fn + "}")

    def text(self, n):
        return None                                      # (not modelled)

    def ev(self, st):
        a, ea = self.a.ev(st)
        if self.fn == "+/-":
            return -a, ea
        r = ref.UNARY[self.fn](a)
        st["big"] = max(st["big"], abs(a), abs(r))
        return r, False

    def xev(self):
        if self.fn == "+/-":
            return -self.a.xev()
        raise ref.Unmodelled(self.fn)


def basic_typed(keys):
    """What Basic makes of a number's keys.  keys_for writes a number
    below 1e-6 with an exponent ("4en7" for 4e-7), and "e" is EE in
    Scientific only: in Basic it is a dead key, so the digits after it
    carry on the same number and every "n" changes its sign.  "4en7" is
    4, nothing, minus, 7: -47."""
    digits = "".join(ch for ch in keys if ch in "0123456789.")
    v = D(digits)
    return -v if keys.count("n") % 2 else v


class BasicNum(Num):
    """A number as the generator's keys enter it in Basic: the keys are
    typed as they are, dead "e" and all, and the value, the expression
    line and the tape are what Basic makes of them."""

    def __init__(self, v):
        self.typed = keys_for(D(v))
        Num.__init__(self, basic_typed(self.typed) if "e" in self.typed else v)

    def keys(self):
        return self.typed


def rnd_num(rng, basic):
    k = rng.random()
    if k < 0.35:
        v = D(rng.randint(0, 999))
    elif k < 0.7:
        v = D(rng.randint(0, 99999)) / (10 ** rng.randint(1, 4))
    elif k < 0.85:
        v = D(rng.randint(1, 999999)) * (10 ** rng.randint(0, 2))
    else:
        v = D(rng.randint(1, 9999)) / (10 ** rng.randint(4, 7))
    if rng.random() < 0.15 and v != 0:
        v = -v
    return (BasicNum if basic else Num)(v.normalize() if v else D(0))


def gen_basic(rng):
    e = rnd_num(rng, True)
    terms = [e]
    ops = []
    for _ in range(rng.randint(1, 5)):
        ops.append(rng.choice("++--xx/"))
        terms.append(rnd_num(rng, True))
    # build the tree by precedence, left to right
    out, pend = [terms[0]], []
    for op, t in zip(ops, terms[1:]):
        if op in "x/":
            out[-1] = Bin(op, out[-1], t)
        else:
            pend.append(op)
            out.append(t)
    tree = out[0]
    for op, t in zip(pend, out[1:]):
        tree = Bin(op, tree, t)
    keys = terms[0].keys() + "".join(Bin.KEY[o] + t.keys() for o, t in zip(ops, terms[1:]))
    text = terms[0].text(9) + "".join(o + t.text(9) for o, t in zip(ops, terms[1:]))
    return tree, keys, text


def gen_tree(rng, depth):
    if depth == 0 or rng.random() < 0.25:
        return rnd_num(rng, False)
    k = rng.random()
    if k < 0.12:
        return Un(rng.choice(["sqrt", "x^2", "1/x", "x^3", "+/-"]), gen_tree(rng, depth - 1))
    if k < 0.24:
        ex = Num(rng.choice(["0", "1", "2", "3", "4", "0.5", "-1", "-2", "1.5"]))
        return Bin("^", gen_tree(rng, depth - 1), ex)
    return Bin(rng.choice("++--xx//"), gen_tree(rng, depth - 1), gen_tree(rng, depth - 1))


def binary_value(tree):
    """The value the calculator should hold for `tree`, by ref.py's
    binary model (numbers, + - x /, change of sign): the value;
    ref.X_NAN where it divides by zero; None where the model doesn't
    apply (functions, powers, overflow)."""
    return ref.binary_result(tree.xev)


def has_un(t):
    if isinstance(t, Un):
        return True
    return isinstance(t, Bin) and (has_un(t.a) or has_un(t.b))


class Case:
    """One generated program: its steps (harness.calctest.Step), and
    `judge`, which says of what was seen after each step and at the
    end whether the calculator was right.

    judge(steps, final) -> (ok, why, shown, want): `steps` is a Seen
    for each step, `final` has the calculator's state after the last
    (display, expr, digits, tape(), and `bad`: the invariants it
    breaks).  It is the same function whichever road the keys took."""

    def __init__(self, gen, i, keys, steps, judge):
        self.gen, self.i, self.keys, self.steps, self.judge = gen, i, keys, steps, judge

    @property
    def name(self):
        return f"{self.gen} #{self.i}"


def float_cases(rng, n, sci):
    """The basic generator's programs (sci: the expression trees'), as
    run_float typed them: clear, then the keys and "=", an error ending
    the sum there.  The same random stream, the same rejections."""
    out = []
    full = 16 if sci else 9
    for i in range(n):
        while True:
            if sci:
                tree = gen_tree(rng, rng.randint(1, 4))
                keys, text = tree.keys(), (None if has_un(tree) else tree.text(16))
                if isinstance(tree, Num):
                    continue
            else:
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
        slack = D(0) if exact else st["big"] * REL
        # one rule for display and tape (ref.result_ok): the binary value
        # where it is modelled, and only there the decimal reference
        xv = binary_value(tree)

        def judge(steps, final, r=r, xv=xv, text=text, slack=slack):
            shown, nd = final.display, final.digits
            ok, reason = ref.result_ok(shown, r, xv, nd, full, slack)
            why = [] if ok else [reason]
            if not ref.expect_error(r, xv) and text is not None and len(text) < 150:
                if final.expr != text + " =":
                    ok = False
                    why.append(f"expression line {final.expr!r} (want {text + ' ='!r})")
                tape = final.tape()
                want_tape = text + " =" if len(text) + 2 < 32 else "..." + (text + " =")[-28:]
                # (the tape's result has the mode's digits, though the display
                # may have had room for fewer)
                res = tape[-1][2:] if tape and tape[-1].startswith("= ") else ""
                if tape[-2:-1] != [want_tape] or not ref.result_ok(res, r, xv, full, full, slack)[0]:
                    ok = False
                    why.append(f"tape {tape[-2:]!r} (want {want_tape!r} and the result)")
            return ok and not final.bad, why + final.bad, shown, ref.want_text(r, xv, nd)
        out.append(Case("sci" if sci else "basic", i, keys + "=",
                        # ("e" is EE in Scientific and a dead key in Basic, on purpose:
                        # basic_typed.  No other key of any case may go untaken.)
                        [Step(keys + "=", prefix=ESC + ESC, stop_on_error=True,
                              dead="" if sci else "e")], judge))
    return out


# ---- Programmer -----------------------------------------------------------
EDGE = [0, 1, 2, 3, 7, 8, 15, 16, 63, 64, 65, 255, 256, 0xFFFF, 0x10000, 0x7FFFFFFF, 0x80000000,
        0xFFFFFFFF, 0x100000000, 0x7FFFFFFFFFFFFFFF, -1, -2, -128, -0x8000000000000000,
        0x123456789ABCDEF0 - (1 << 64) * 0, 0x0F0F0F0F0F0F0F0F, 0x5555555555555555]
IKEY = {"+": "+", "-": "-", "x": "*", "/": "/", "AND": "&", "OR": "|", "mod": "%"}


def rnd_int(rng):
    k = rng.random()
    if k < 0.4:
        return ref.wrap(rng.choice(EDGE))
    if k < 0.7:
        return rng.randint(0, 1000)
    return ref.wrap(rng.getrandbits(rng.choice([8, 16, 32, 48, 64])))


def int_keys(v, base, rng):
    """Keys that enter v in `base` (decimal: digits, then +/- if negative;
    hex and octal: the unsigned pattern)."""
    if base == 10:
        if v == -(1 << 63):
            return None                                  # (can't be typed as a magnitude)
        return str(abs(v)) + ("{+/-}" if v < 0 else "")
    u = v & ref.M64
    s = f"{u:x}" if base == 16 else f"{u:o}"
    if base == 16 and rng.random() < 0.5:
        s = "".join("{" + ch.upper() + "}" if ch in "abcdef" and rng.random() < 0.5 else ch for ch in s)
    return s


def gen_prog(rng, base):
    """-> (keys, value or None).  A flat chain with the calculator's
    precedence, some operands bracketed sub-chains, some with a unary
    operator applied."""
    def operand(depth):
        if depth and rng.random() < 0.2:
            k, v = chain(depth - 1, rng.randint(1, 2))
            return "(" + k + ")", v
        while True:
            v = rnd_int(rng)
            k = int_keys(v, base, rng)
            if k is not None:
                break
        if rng.random() < 0.25:
            u = rng.choice(list(ref.IUN))
            v = ref.IUN[u](v)
            k += "{" + u + "}"
        return k, v

    def chain(depth, nops):
        ks, vals, ops = [], [], []
        k, v = operand(depth)
        ks.append(k)
        vals.append(v)
        for _ in range(nops):
            op = rng.choice(list(ref.IBIN))
            k, v = operand(depth)
            if op in ("x\xaby", "x\xbby") and rng.random() < 0.8:
                v = rng.choice([0, 1, 4, 8, 31, 32, 63, 64, 65])
                k = int_keys(v, base, rng)
            ops.append(op)
            ks.append(("{" + op + "}") if op not in IKEY or rng.random() < 0.5 else IKEY[op])
            ks.append(k)
            vals.append(v)
        # evaluate by precedence, left-associative
        vs, os_ = [vals[0]], []
        for op, v in zip(ops, vals[1:]):
            while os_ and ref.IPREC[os_[-1]] >= ref.IPREC[op]:
                b = vs.pop()
                a = vs.pop()
                vs.append(ref.IBIN[os_.pop()](a, b))
            os_.append(op)
            vs.append(v)
        while os_:
            b = vs.pop()
            a = vs.pop()
            vs.append(ref.IBIN[os_.pop()](a, b))
        return "".join(ks), vs[0]
    try:
        return chain(1, rng.randint(1, 4))
    except ref.NaN:
        return None, None


def prog_cases(rng, n):
    """Programmer's programs, as run_prog ran them: clear, the base it
    is typed in, the keys and "=" (an error ending it there); then, if
    it has a value and is to be read in another base, that base.  A
    program whose keys could not be had (see _prog_keys_only) is passed
    over, its number with it."""
    names = {16: "HEX", 10: "DEC", 8: "OCT"}
    out = []
    for i in range(n):
        base = rng.choice([16, 10, 8])
        show = rng.choice([16, 10, 8])
        state = rng.getstate()
        keys, v = gen_prog(rng, base)
        if keys is None:                                 # a division by zero: regenerate for
            rng.setstate(state)                          # the keys, expect the error
            try:
                keys = None
                keys, v = _prog_keys_only(rng, base)
            except Exception:
                continue
        steps = [Step(keys + "=", prefix=ESC + ESC + "{" + names[base] + "}", stop_on_error=True)]
        if v is not None and show != base:
            steps.append(Step("{" + names[show] + "}"))
        else:
            show = base

        def judge(steps, final, v=v, show=show):
            shown = final.display
            if v is None:
                ok, want = shown == "Not a number", "Not a number"
            else:
                want = ref.fmt_int(v, show)
                ok = shown == want or shown == ref.fmt_int(v, show, sep=False)   # (too wide with separators)
            return ok and not final.bad, list(final.bad), f"{names[show]} {shown}", want
        out.append(Case("prog", i, f"{names[base]} {keys}=", steps, judge))
    return out


def _prog_keys_only(rng, base):
    """gen_prog again from the same state, keeping the keys of a chain
    whose evaluation divides by zero."""
    real = dict(ref.IBIN)
    try:
        ref.IBIN["/"] = lambda a, b: 0 if b == 0 else real["/"](a, b)
        ref.IBIN["mod"] = lambda a, b: 0 if b == 0 else real["mod"](a, b)
        keys, _ = gen_prog(rng, base)
    finally:
        ref.IBIN.update(real)
    return keys, None


# ---- RPN -------------------------------------------------------------------
def rpn_cases(rng, n):
    """Random stack programs against a four-level stack with HP's lift
    rules: Enter copies X up and the next number replaces it; after
    anything else a number lifts.  T is copied down on a drop.

    As run_rpn ran them: clear, the keys; then the whole stack is read
    by rolling it, four times, which puts it back.  A program the
    reference can't judge (Unstable) is passed over, its number with
    it."""
    out = []
    for i in range(n):
        stack = [D(0)] * 4                               # X Y Z T
        lift, keys, st, dead = False, "", {"big": D(0)}, False
        entered = typing = False                     # typing: a number with no Enter after it
        steps = rng.randint(3, 10)
        try:
            for _ in range(steps):
                k = rng.random()
                if (k < 0.45 and not typing) or not entered:
                    v = rnd_num(rng, False)
                    if lift:
                        stack = [v.v, stack[0], stack[1], stack[2]]
                    else:
                        stack[0] = v.v
                    keys += v.keys()
                    entered, lift, typing = True, True, True
                    if rng.random() < 0.6:
                        stack = [stack[0], stack[0], stack[1], stack[2]]
                        keys += "\r"
                        lift, typing = False, False
                elif k < 0.8:
                    op = rng.choice("++--xx//")
                    typing = False
                    keys += Bin.KEY[op]                  # (sent even if it is the one that fails)
                    r = ref.BINARY[op](stack[1], stack[0])
                    if op in "+-" and (r == 0 or abs(r) < D("1e-6") * max(abs(stack[0]), abs(stack[1]))):
                        raise Unstable
                    st["big"] = max(st["big"], abs(r), abs(stack[0]), abs(stack[1]))
                    stack = [r, stack[2], stack[3], stack[3]]
                    lift = True
                elif k < 0.88:
                    fn = rng.choice(["sqrt", "x^2", "1/x"])
                    typing = False
                    keys += "{fn:" + fn + "}"
                    r = ref.UNARY[fn](stack[0])
                    st["big"] = max(st["big"], abs(r))
                    stack[0] = r
                    lift = True
                elif k < 0.94:
                    stack = [stack[1], stack[0], stack[2], stack[3]]
                    keys += "("                          # x<>y
                    lift, typing = True, False
                else:
                    stack = [stack[1], stack[2], stack[3], stack[0]]
                    keys += ")"                          # roll down
                    lift, typing = True, False
        except ref.NaN:
            dead = True
        except Unstable:
            continue
        todo = [Step(keys, prefix=ESC + ESC)]
        if not dead:
            todo += [Step(")") for _ in range(4)]        # read the whole stack by rolling

        def judge(steps, final, dead=dead, stack=tuple(stack), big=st["big"]):
            ok, why = True, []
            if dead:
                ok = steps[0].display == "Not a number"
                if not ok:
                    why.append("want Not a number")
            else:
                for lvl in range(4):
                    shown = steps[lvl].display
                    good, _ = ref.shown_ok(shown, stack[lvl], steps[lvl].digits, big * REL * 4 + D("1e-30"))
                    if not good:
                        ok = False
                        why.append(f"level {'XYZT'[lvl]}: {shown!r} (reference "
                                   f"{ref.fmt_float(stack[lvl], 16)!r})")
            want = "Not a number" if dead else ref.fmt_float(stack[0], 16)
            return ok and not final.bad, why + final.bad, steps[0].display, want
        out.append(Case("rpn", i, keys, todo, judge))
    return out


def classic_cases(rng, n):
    """Classic mode: tests/classic_ref.py's sequences, a step a key, the
    display after each against the model of Apple's Calculator.  A key
    Apple's hasn't is one the key map declines there, and is said to be
    (Step's `dead`); it must change nothing that shows."""
    import classic_ref
    out = []
    for i in range(n):
        keys = classic_ref.gen_classic(rng)
        want = classic_ref.steps(keys)
        todo = [Step(k, prefix=ESC if j == 0 else "", dead=k if k in classic_ref.IGNORED else "")
                for j, k in enumerate(keys)]

        def judge(steps, final, want=want):
            got = [s.display for s in steps]
            at = next((j for j, (a, b) in enumerate(zip(got, want)) if a != b), None)
            why = [] if at is None else [f"key {at}: shows {got[at]!r}, the model {want[at]!r}"]
            if any(s.err for s in steps):
                why.append("the error flag was set (Classic has no error state)")
            return not why, why, got[-1] if got else "", want[-1] if want else ""
        out.append(Case("classic", i, keys, todo, judge))
    return out


# ---- the generators, and where each one's cases start from -------------------
class Generator:
    """A generator's cases, and the state a machine is in before the
    first of them (harness.calctest.setup_for; tests/common.Calc.reset
    for the window)."""

    def __init__(self, name, cases, mode, rpn=False, tape=False, keys="", max_out=1536):
        self.name, self.cases, self.mode, self.rpn, self.tape = name, cases, mode, rpn, tape
        self.keys = keys                                 # typed once, after the reset ("{Rad}")
        self.max_out = max_out                           # a case's output, at most (a look a step)

    def make(self, seed, n):
        return self.cases(random.Random(f"{seed}/{self.name}"), n)


GENERATORS = {g.name: g for g in (
    Generator("basic", lambda rng, n: float_cases(rng, n, False), "Basic", tape=True),
    Generator("sci", lambda rng, n: float_cases(rng, n, True), "Scientific", tape=True),
    Generator("prog", prog_cases, "Programmer"),
    Generator("rpn", rpn_cases, "Scientific", rpn=True),
    # (a look after every key, of sequences of up to a hundred or so)
    Generator("classic", classic_cases, "Classic", max_out=8192),
)}


class Final:
    """What `judge` is given for the end of a console case: the last
    look, the tape lines the case itself wrote, and the invariants the
    state breaks.  (`tape()` is the case's own lines and no others: a
    case that should have written to the tape and did not is not
    passed by the lines the case before it left there.  The case:
    the same case twice, the second write suppressed.)"""

    def __init__(self, got):
        from test_console import invariants
        last = got.final
        self.display, self.expr, self.digits = last.display, last.expr, last.digits
        self.tape = got.tape_added
        self.bad = invariants(last)


def judged(case, got):
    """A case and what the console made of it -> (ok, why, shown, want).
    A case that crashed, hung or was cut short is never right, and is
    not asked about."""
    if got.why:
        return False, list(got.why), "(no result)", ""
    return case.judge(got.steps, Final(got))


def row(case, got):
    """Everything a case showed, as plain data: what --digest hashes,
    and what two runs must have the same of to be the same run.  (All
    but two things that are the machine's history and not the case's:
    how many beeps it has made since it was started, and what its tape
    held before the case.  The beeps of each step, the first included,
    and the tape lines the case itself wrote are the case's, and are
    here: both are counted in the machine from the case's first key.
    A case that stops at an error before it writes a line has no tape
    lines here, whatever the case before it left on the tape (`-k sci
    --seed 1 --n 146`, case 73); and one that wrote a
    whole turn of the tape, 24 lines, has 24, and is not the same as
    one that wrote none.)"""
    ok, why, shown, want = judged(case, got)
    steps = [[s.display, s.expr, s.digits, s.err, s.xreg.hex(), b]
             for s, b in zip(got.steps, got.beeps())]
    words = [] if got.final is None else \
        [got.final.word(w) for w in ("Mode", "Base", "ErrFlag", "RPNOn", "VSP", "OSP", "Entering")]
    tape, lines = [], 0
    if got.final is not None:
        lines = got.lines
        tape = got.tape_added() if got.final._tape else []
    return [case.name, case.keys, steps, words, tape, lines, ok, why]


def run_generator(gen, seed, n, *, shards=1, widths=None, verbose=False, stats=None):
    """-> (cases, what each came back as, failures)."""
    cases = gen.make(seed, n)
    results = run_stepped([c.steps for c in cases], mode=gen.mode, rpn=gen.rpn, tape=gen.tape,
                          keys=gen.keys, widths=widths, shards=shards, stats=stats,
                          max_out=gen.max_out)
    fails = 0
    for case, got in zip(cases, results):
        ok, why, shown, want = judged(case, got)
        if not ok or verbose:
            print(f"{'ok  ' if ok else 'FAIL'} {case.name} {case.keys!r} -> {shown!r} "
                  f"(reference {want!r}) {'; '.join(why)}", flush=True)
            if got.hang is not None:
                print(str(got.hang), flush=True)
        fails += not ok
    return cases, results, fails


def selftest():
    """The judges, with no machine: a calculator that shows the same
    wrong thing whatever was typed must fail every case of every
    generator, and so must a case that came back crashed, however good
    its display.  (That they pass a right calculator is what every run
    shows; this is that they can fail a wrong one.)

    The wrong thing is 1e4000, out of reach of every allowance.  A
    nearer one is not always caught, and that is the rule's doing, not
    the judge's: where the reference is not the binary value, the
    allowance is 5e-18 of the largest intermediate value, so a sum that
    divides by something near 1e27 allows an error near 1e10 in a
    result near 1e-20 (seed 1's sci #16 would pass a display of
    12345.5).  The rule is as it was when the window ran these."""
    from harness.calctest import Seen, Stepped

    class Last:
        display, expr, digits = "1e4000", "?", 16
        _tape = True

        lines = 2

        def tape(self):
            return ["?", "= 1e4000"]

        def tape_new(self):
            return self.tape()

        def word(self, name):
            return {"Mode": 1, "Base": 10}.get(name, 0)

        def raw(self, name):
            return bytes(10)
        crashed = cut = False
    bad = 0
    for name, gen in GENERATORS.items():
        cases = gen.make(1, 40)
        wrong = crashed = 0
        for case in cases:
            seen = [Seen("1e4000", "?", 16, 0, 0) for _ in case.steps]
            wrong += not judged(case, Stepped(seen, Last(), []))[0]
            crashed += not judged(case, Stepped(seen, Last(), ["crashed (BRK)"]))[0]
        ok = wrong == len(cases) == crashed
        bad += not ok
        print(f"self-test: {name}: {len(cases)} cases; a wrong display failed {wrong}, a crash failed "
              f"{crashed}" + ("" if ok else "  <-- NOT every one"))
    print("self-test: " + ("as it should be" if not bad else f"{bad} generator(s) let a wrong answer pass"))
    # The digest's row for a case that stops at an error before it writes to the
    # tape: the same on a machine whose tape holds the case before's lines as on
    # one just started (one shard and two put that run's case 73 on each).  A beep in
    # a case's only step is in the row.  And 24 lines written are not none.
    class Tail(Last):
        def __init__(self, lines, added):
            self._lines, self.lines = lines, added

        def tape(self):
            return list(self._lines)

        def tape_new(self):
            return list(self._lines[-self.lines:]) if self.lines else []

        def word(self, name):
            return {"Mode": 1, "Base": 10}.get(name, 0)
    case = GENERATORS["sci"].make(1, 1)[0]
    stop = [Seen("Not a number", "", 16, 1, 1)]
    old = ["72's sum =", "= 72"]
    used = row(case, Stepped(stop, Tail(old, 0), []))
    new = row(case, Stepped(stop, Tail([], 0), []))
    quiet = row(case, Stepped([Seen("Not a number", "", 16, 1, 0)], Tail([], 0), []))
    wrote = row(case, Stepped(stop, Tail(old + ["mine =", "= 1"], 2), []))
    turn = row(case, Stepped(stop, Tail([f"line {k}" for k in range(24)], 24), []))
    rows_ok = (used == new and used[4] == [] and used[2][0][-1] == 1 and quiet != new
               and wrote[4] == ["mine =", "= 1"] and turn != new and turn[5] == 24
               and len(turn[4]) == 24)
    print("self-test: a row has the case's own tape lines and beeps, and no earlier case's; "
          "a whole turn of the tape is 24 lines, not none: "
          + ("as it should be" if rows_ok else f"WRONG: {used[4]!r} / {new[4]!r} / {wrote[4]!r}; "
             f"beeps {used[2][0][-1]}, {quiet[2][0][-1]}; a turn {turn[5]}"))
    bad += not rows_ok
    # The oracle reads the case's own tape lines: the same Basic case twice, and
    # the second time nothing written.  With the first run's lines still on the
    # tape the second passed, and on a machine just started it failed.
    case = next(c for c in GENERATORS["basic"].make(7, 541) if c.keys == "210084+4en7-6172.8=")
    shown = [Seen("203,864.2", "210084+-47-6172.8 =", 9, 0, 0)]
    mine = ["210084+-47-6172.8 =", "= 203,864.2"]

    class Basic(Tail):
        display, expr, digits = "203,864.2", "210084+-47-6172.8 =", 9

        def word(self, name):
            return {"Mode": 0, "Base": 10, "SepOn": 1, "TapeOn": 1}.get(name, 0)
    wrote = judged(case, Stepped(shown, Basic(mine, 2), []))[0]
    stale = judged(case, Stepped(shown, Basic(mine, 0), []))[0]
    fresh = judged(case, Stepped(shown, Basic([], 0), []))[0]
    oracle_ok = wrote and not stale and not fresh
    print("self-test: a case that wrote nothing to the tape fails, whatever the case before "
          f"left there: {'as it should be' if oracle_ok else f'WRONG: wrote {wrote}, the lines left by another {stale}, none {fresh}'}")
    bad += not oracle_ok
    return 1 if bad else 0


def shardtest():
    """With the emulator: a case's output is the same size, and its
    verdict the same, on one machine and on two.  The
    table: 31 cases of 1+1=, one of 123456789+1=, and that one again with
    empty steps after it (33 of them then; 30 now that a snapshot is
    four bytes longer, to stand as near the limit).  The snapshot taken
    before a case's first key was as long as the display the case
    before had left: 1,540 bytes behind the long case on one machine,
    which was cut short at the limit of 1,536, and 1,517 on a machine
    of its own, which passed.  Batches are cut at 32 cases, so the last
    case follows the long one on one machine and starts a machine of
    its own on two.  -> exit status."""
    from harness.calctest import Step, run_stepped
    one = [Step("1+1=", prefix=ESC + ESC)]
    long_ = [Step("123456789+1=", prefix=ESC + ESC)]
    table = [one] * 31 + [long_, long_ + [Step("")] * 30]
    rows = []
    for shards in (1, 2):
        got = run_stepped(table, mode="Basic", shards=shards, per_batch=32)
        rows.append([(g.wrote, bool(g.why), g.shard) for g in got])
        last = got[-1]
        print(f"{shards} machine(s): the last case wrote {last.wrote} bytes on machine "
              f"{last.shard}: {'; '.join(last.why) or 'whole'}")
    same = [r[:2] for r in rows[0]] == [r[:2] for r in rows[1]]
    apart = rows[1][-1][2] != rows[1][0][2]
    ok = same and apart and not any(why for _, why, _ in rows[0] + rows[1])
    print("shard test: every case's output is the same size and as fit to judge on one machine "
          f"as on two: {'yes' if ok else 'NO'}"
          + ("" if apart else " (the two machines did not get a part each: nothing was shown)"))
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv:
        return selftest()
    if "--shardtest" in sys.argv:
        return shardtest()
    arg = lambda name, default: (sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default)
    seed, n, flt = int(arg("--seed", 1)), int(arg("--n", 60)), arg("-k", "")
    shards, xml = int(arg("--shards", 1)), arg("--junit-xml", "")
    verbose = "-v" in sys.argv
    if flt and flt not in GENERATORS:
        print(f"no generator {flt!r}: {', '.join(GENERATORS)}", file=sys.stderr)
        return 2
    widths = WIDTHS.read_bytes() if WIDTHS.exists() and "--own-digits" not in sys.argv else None
    print("display fitted by " + ("the NDA's font widths (build/dyntab.bin)" if widths else
                                  "the built-in digits' widths (run tests/fidelity.py once for the font's)"),
          flush=True)
    fails, t0, junit, digests = 0, time.monotonic(), [], {}
    for name, gen in GENERATORS.items():
        if flt and flt != name:
            continue
        stats = {}
        cases, results, f = run_generator(gen, seed, n, shards=shards, widths=widths, verbose=verbose,
                                          stats=stats)
        blob = json.dumps([row(c, g) for c, g in zip(cases, results)], sort_keys=True).encode()
        digests[name] = hashlib.sha256(blob).hexdigest()
        print(f"{name}: {n} programs, {f} failure(s)"
              f" ({len(cases)} cases in {stats['seconds']:.2f} s, {stats['batches']} batch(es), "
              f"{stats['boots']} machine(s))"
              + (f"; sha256 {digests[name]}" if "--digest" in sys.argv else ""), flush=True)
        fails += f
        if xml:
            from gstest import xunit
            for case, got in zip(cases, results):
                ok, why, shown, want = judged(case, got)
                outcome = "pass" if ok else "hang" if got.hang is not None else "fail"
                junit.append(xunit.Case(f"{case.name} {case.keys}", outcome, why[0] if why else "",
                                        "\n".join(why + ([str(got.hang)] if got.hang else [])),
                                        None, f"fuzz.{name}.seed{seed}"))
    if xml:
        from gstest import xunit
        Path(xml).write_text(xunit.junit_xml(junit, "gscalc.fuzz", seconds=time.monotonic() - t0))
    print(f"seed {seed}: {fails} failure(s), {time.monotonic() - t0:.1f} s in all"
          + (f", {shards} shards" if shards > 1 else ""))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
