"""classic_ref.py -- a reference model of Classic mode: Apple's
Calculator desk accessory (System 6, version 1.1), as measured from it
with tools/applecalc.py.  Exact arithmetic (fractions), rounded where
SANE rounds: to a 64-bit mantissa after every operation, and to ten
decimal digits for the display.

    m = Classic()
    m.type("2+3*4=")        # -> the display after each key
    m.display               # ' 20.'

The display text is the string Apple's keeps, which starts with a space
for a result that isn't negative; the window doesn't show the space.
"""
from __future__ import annotations

import random
from fractions import Fraction

EMIN = -16383                    # SANE extended: smallest exponent
EMAX = 16384                     # 2**EMAX overflows
ENTRY_MAX = 19                   # characters typed
IGNORED = "cCxX%n_^!eEp()&|~<>o:, \x7f\x08"       # keys ours takes elsewhere; Apple's takes none
# (not h or H: in Apple's they switch to hexadecimal and back)


class Num:
    """kind 'f' (finite; mag >= 0 a Fraction), 'i' (infinite) or 'n'."""
    __slots__ = ("kind", "neg", "mag")

    def __init__(self, kind="f", neg=False, mag=Fraction(0)):
        self.kind, self.neg, self.mag = kind, neg, mag

    def __repr__(self):
        return {"i": "-inf" if self.neg else "inf", "n": "nan"}.get(
            self.kind, ("-" if self.neg else "") + str(float(self.mag)))


NAN = Num("n")
ZERO = Num()


def _ilog2(q):
    e = q.numerator.bit_length() - q.denominator.bit_length()
    if Fraction(2) ** e > q:
        e -= 1
    return e


def _round(q):
    """Fraction -> nearest integer, ties to even."""
    n, d = q.numerator, q.denominator
    f, r = divmod(n, d)
    if 2 * r > d or (2 * r == d and f & 1):
        f += 1
    return f


def ext(neg, q):
    """The extended nearest (neg, q)."""
    if q == 0:
        return Num("f", neg)
    e = max(_ilog2(q), EMIN)
    unit = Fraction(2) ** (e - 63)
    m = _round(q / unit) * unit
    if m >= Fraction(2) ** EMAX:
        return Num("i", neg)
    return Num("f", neg, m)


def add(a, b, sub=False):
    if sub:
        b = Num(b.kind, not b.neg, b.mag)
    if "n" in (a.kind, b.kind):
        return NAN
    if a.kind == "i" or b.kind == "i":
        if a.kind == b.kind:
            return a if a.neg == b.neg else NAN
        return a if a.kind == "i" else b
    s = (-a.mag if a.neg else a.mag) + (-b.mag if b.neg else b.mag)
    if s == 0:
        return Num("f", a.neg and b.neg)            # -0 only from -0 + -0
    return ext(s < 0, abs(s))


def mul(a, b):
    if "n" in (a.kind, b.kind):
        return NAN
    neg = a.neg != b.neg
    if a.kind == "i" or b.kind == "i":
        other = b if a.kind == "i" else a
        return NAN if other.kind == "f" and other.mag == 0 else Num("i", neg)
    return ext(neg, a.mag * b.mag)


def div(a, b):
    if "n" in (a.kind, b.kind):
        return NAN
    neg = a.neg != b.neg
    if a.kind == "i":
        return NAN if b.kind == "i" else Num("i", neg)
    if b.kind == "i":
        return Num("f", neg)
    if b.mag == 0:
        return NAN if a.mag == 0 else Num("i", neg)
    return ext(neg, a.mag / b.mag)


OPS = {"+": add, "-": lambda a, b: add(a, b, True), "*": mul, "/": div}


def ten_digits(q):
    """q > 0 -> (digits, k): q rounded to digits * 10**k, digits of ten
    figures."""
    k = (q.numerator.bit_length() - q.denominator.bit_length()) * 30103 // 100000 - 10
    while q / Fraction(10) ** k >= 10 ** 10:
        k += 1
    while q / Fraction(10) ** k < 10 ** 9:
        k -= 1
    d = _round(q / Fraction(10) ** k)
    if d == 10 ** 10:
        d, k = 10 ** 9, k + 1
    return d, k


def shown(v):
    """The value the display's ten digits stand for."""
    if v.kind != "f" or v.mag == 0:
        return v
    d, k = ten_digits(v.mag)
    return ext(v.neg, d * Fraction(10) ** k)


def fmt(v):
    if v.kind == "i":
        return "Infinity"
    if v.kind == "n":
        return "Not a number"
    sign = "-" if v.neg else " "
    if v.mag == 0:
        return sign + "0."
    d, k = ten_digits(v.mag)
    s, p = str(d), 10 + k                          # p digits before the point
    if not -8 <= p <= 10:
        return f"{sign}{s[0]}.{s[1:]}e{'+' if p - 1 >= 0 else '-'}{abs(p - 1)}"
    s = s.rstrip("0")
    if p <= 0:
        return sign + "." + "0" * -p + s
    return sign + s[:p].ljust(p, "0") + "." + s[p:]


def parse(text):
    if text == ".":
        return NAN                  # (Apple's: a point alone is not a number)
    whole, _, frac = text.partition(".")
    return ext(False, Fraction(int((whole + frac) or "0"), 10 ** len(frac)))


class Classic:
    def __init__(self):
        self.clear()

    def clear(self):
        self.acc, self.arg = ZERO, ZERO
        self.op = None              # the operator waiting, or last used
        self.active = False         # ...pressed since the last "="
        self.entering = False
        self.other = False          # a key Apple's hasn't, since the last it has
        self.text = ""
        self.display = "0."

    def key(self, ch):
        if ch in "0123456789.":
            self._type(ch)
        elif ch in "+-*/":
            if self.entering:
                self.arg = parse(self.text)
                self.acc = OPS[self.op](self.acc, self.arg) if self.active else self.arg
                self.entering = False
                self.display = fmt(self.acc)
            self.op, self.active, self.other = ch, True, False
        elif ch in "=\r":
            if self.entering:
                self.arg = parse(self.text)
                if self.active:
                    self.acc = OPS[self.op](self.acc, self.arg)
                else:
                    self.acc, self.op = self.arg, None
            elif self.other:        # the display, as if typed
                self.arg = shown(self.acc)
                if self.active:
                    self.acc = OPS[self.op](self.acc, self.arg)
                else:
                    self.acc, self.op = self.arg, None
            elif self.active:
                self.arg = shown(self.acc)
                if self.op == "/":
                    self.acc = Num("f", False, Fraction(1))
                self.acc = OPS[self.op](self.acc, self.arg)
            elif self.op:
                self.acc = OPS[self.op](self.acc, self.arg)
            self.active = self.entering = self.other = False
            self.display = fmt(self.acc)
        elif ch == "\x1b":
            self.clear()
        else:
            self.other = True
        return self.display

    def _type(self, ch):
        if not self.entering:
            self.text, self.entering = "", True
        if len(self.text) < ENTRY_MAX and not (ch == "." and "." in self.text) \
                and not (ch == "0" and self.text == "0"):
            self.text += ch
        self.display = self.text

    def type(self, keys):
        return [self.key(k) for k in keys]

    def value(self):
        """What leaves with a change of mode: the number shown."""
        return parse(self.text) if self.entering else self.acc


def steps(keys):
    return Classic().type(keys)


# ---- the fuzz generator ------------------------------------------------------
def gen_number(rng):
    r = rng.random()
    if r < 0.45:
        return str(rng.randint(0, 999))
    if r < 0.6:
        return "".join(rng.choice("0123456789") for _ in range(rng.randint(1, 21)))
    if r < 0.85:
        return (str(rng.randint(0, 99999)) if rng.random() < 0.8 else "") + "." + \
            "".join(rng.choice("0123456789") for _ in range(rng.randint(0, 12)))
    if r < 0.93:
        return "0." + "0" * rng.randint(3, 14) + str(rng.randint(1, 99999))
    return rng.choice(["0", "00", "0.", ".", "..5", "1.2.3", "007", "0.0", "9999999999", "9999999999.5",
                       "99999999995", "1234567890.5", "1234567891.5", "0.000000001", "0.0000000001"])


def gen_classic(rng):
    """One key sequence, from clear."""
    r = rng.random()
    if r < 0.06:                    # towards Infinity or 0: squaring (and reciprocals)
        s = gen_number(rng) + rng.choice(["*=", "*=", "/=*=", "0-" + gen_number(rng) + "*="])
        return s + "*=" * rng.randint(3, 13) + rng.choice(["", "=", "/=", "+1=", "-=", "*0="])
    out = []
    for _ in range(rng.randint(1, 9)):
        r = rng.random()
        if r < 0.55:
            out.append(gen_number(rng))
        if r < 0.9 or not out:
            out.append(rng.choice("+-*/" * 6 + "=" * 10))
        elif r < 0.94:
            out.append(rng.choice(IGNORED))
        elif r < 0.97:
            out.append("\x1b")
        else:
            out.append(rng.choice(["==", "===", "+-", "*/", "/=", "-=", "/0=", "0/0="]))
    return "".join(out) + rng.choice(["=", "=", "=", "==", "", "/=", "+="])


def classic_cases(seed, n):
    rng = random.Random(seed)
    return [gen_classic(rng) for _ in range(n)]
