#!/usr/bin/env python3
"""Differential fuzzing: random well-formed calculations typed into the
calculator and compared with an independent reference (tests/ref.py).

    python3 tests/test_fuzz.py [--seed N] [--n N] [-k basic|sci|prog|rpn] [-v]

Four generators, each seeded and repeatable:
  basic  chains of + - x / on decimal numbers (no brackets), by precedence
  sci    expression trees: + - x / ^, brackets, functions, signs
  prog   64-bit integer expressions in hex, decimal and octal: every
         binary and unary operator, by the calculator's precedence
  rpn    stack programs: Enter, operators, functions, swap, roll

Floating point: the display must be the reference correctly rounded to
the digits shown, allowing a relative error of 5e-18 of the largest
intermediate value; and when every step is exact in decimal (+ - x on
decimal numbers) no allowance at all: the display must be exactly the
decimal answer.  Integers are always exact.  The expression line and
the tape are checked against the text of what was typed.
"""
import random
import sys
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ref                                              # noqa: E402
from common import Calc, keys_for, shot, ESC            # noqa: E402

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
    return Num(v.normalize() if v else D(0))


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


def has_un(t):
    if isinstance(t, Un):
        return True
    return isinstance(t, Bin) and (has_un(t.a) or has_un(t.b))


def run_float(c, rng, n, sci, verbose):
    fails = 0
    c.reset("Scientific" if sci else "Basic")
    c.key("t", cmd=True)                                 # tape on: its lines are checked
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
        c.clear()
        c.run(keys + "=", stop_on_error=True)       # (an error ends the sum there)
        shown, nd = c.display, c.digits
        slack = D(0) if exact else st["big"] * REL
        ok, units = ref.shown_ok(shown, r, nd, slack)
        why = []
        if not ok:
            why.append("value")
        if ok and r is not None and exact and nd == (16 if sci else 9):
            want = ref.fmt_float(r, nd)
            if shown != want:
                ok = False
                why.append(f"format (want {want!r})")
        if r is not None and text is not None and len(text) < 150:
            if c.expr != text + " =":
                ok = False
                why.append(f"expression line {c.expr!r} (want {text + ' ='!r})")
            tape = c.tape()
            want_tape = text + " =" if len(text) + 2 < 32 else "..." + (text + " =")[-28:]
            # (the tape's result has the mode's digits, though the display
            # may have had room for fewer)
            res = tape[-1][2:] if tape and tape[-1].startswith("= ") else ""
            if tape[-2:-1] != [want_tape] or not ref.shown_ok(res, r, 16 if sci else 9, slack)[0]:
                ok = False
                why.append(f"tape {tape[-2:]!r} (want {want_tape!r} and the result)")
        bad = c.invariants()
        if bad:
            ok = False
            why += bad
        if not ok or verbose:
            want = "Not a number" if r is None else ref.fmt_float(r, nd)
            print(f"{'ok  ' if ok else 'FAIL'} {'sci' if sci else 'basic'} #{i} {keys + '='!r} -> {shown!r} "
                  f"(reference {want!r}{', exact' if exact else ''}) {'; '.join(why)}", flush=True)
        fails += not ok
    c.key("t", cmd=True)
    return fails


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


def run_prog(c, rng, n, verbose):
    fails = 0
    c.reset("Programmer")
    names = {16: "HEX", 10: "DEC", 8: "OCT"}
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
        c.clear()
        c.click(names[base])
        c.run(keys + "=", stop_on_error=True)
        if v is not None and show != base:
            c.click(names[show])
        else:
            show = base
        shown = c.display
        if v is None:
            ok, want = shown == "Not a number", "Not a number"
        else:
            want = ref.fmt_int(v, show)
            ok = shown == want or shown == ref.fmt_int(v, show, sep=False)   # (too wide with separators)
        bad = c.invariants()
        if not ok or bad or verbose:
            print(f"{'ok  ' if ok and not bad else 'FAIL'} prog #{i} {names[base]} {keys + '='!r} -> "
                  f"{names[show]} {shown!r} (reference {want!r}) {'; '.join(bad)}", flush=True)
        fails += (not ok) or bool(bad)
    c.click("DEC")
    return fails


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
def run_rpn(c, rng, n, verbose):
    """Random stack programs against a four-level stack with HP's lift
    rules: Enter copies X up and the next number replaces it; after
    anything else a number lifts.  T is copied down on a drop."""
    fails = 0
    c.reset("Scientific", rpn=True)
    for i in range(n):
        c.clear()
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
        c.run(keys)
        ok, why = True, []
        if dead:
            ok = c.display == "Not a number"
            if not ok:
                why.append("want Not a number")
        else:
            got = []
            for lvl in range(4):                         # read the whole stack by rolling
                shown = c.display
                good, _ = ref.shown_ok(shown, stack[lvl], c.digits, st["big"] * REL * 4 + D("1e-30"))
                got.append(shown)
                if not good:
                    ok = False
                    why.append(f"level {'XYZT'[lvl]}: {shown!r} (reference {ref.fmt_float(stack[lvl], 16)!r})")
                c.key(")")
        bad = c.invariants()
        if not ok or bad or verbose:
            print(f"{'ok  ' if ok and not bad else 'FAIL'} rpn #{i} {keys!r} {'; '.join(why + bad)}", flush=True)
        fails += (not ok) or bool(bad)
    c.key("r", cmd=True)
    return fails


def main():
    arg = lambda name, default: (sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default)
    seed, n, flt = int(arg("--seed", 1)), int(arg("--n", 60)), arg("-k", "")
    verbose = "-v" in sys.argv
    c = Calc()
    fails = 0
    try:
        for name, run in (("basic", lambda r: run_float(c, r, n, False, verbose)),
                          ("sci", lambda r: run_float(c, r, n, True, verbose)),
                          ("prog", lambda r: run_prog(c, r, n, verbose)),
                          ("rpn", lambda r: run_rpn(c, r, n, verbose))):
            if flt and flt != name:
                continue
            f = run(random.Random(f"{seed}/{name}"))
            print(f"{name}: {n} programs, {f} failure(s)", flush=True)
            if f:
                shot(c.emu, f"fuzz_fail_{name}")
            fails += f
    finally:
        c.close()
    print(f"seed {seed}: {fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
