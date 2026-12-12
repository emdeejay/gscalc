"""An independent reference for the calculator's arithmetic.

Floating point: Python's `decimal` at 60 digits (the calculator works in
SANE's 80-bit extended, 19 digits, and shows 9 or 16), with the
elementary functions built here from series, so nothing is shared with
the code under test.  Programmer mode: Python integers wrapped to 64
bits.  `shown_ok` says whether a display string is the reference value
correctly rounded to the digits the display had.
"""
import math
from decimal import Decimal as D, getcontext, localcontext, ROUND_HALF_EVEN

getcontext().prec = 60
PI = D("3.14159265358979323846264338327950288419716939937510582097494459")
LN2 = D(2).ln()
MAX_EXT = D("1.18973149535723176502e4932")      # largest extended


class NaN(Exception):
    """The reference result is undefined or out of range."""


def ext(x):
    """x rounded as the calculator holds it: to a 64-bit mantissa
    (SANE extended), nearest-even.  Functions are judged at this value,
    not at the decimal typed: near a function's steep places the two
    differ by more than the display shows."""
    if x == 0:
        return x
    with localcontext() as c:
        c.prec = 80
        e = int((abs(x).ln() / D(2).ln()).to_integral_value(rounding="ROUND_FLOOR"))
        e = max(e, -16382)                            # (denormals: fixed spacing)
        unit = D(2) ** (e - 63)
        m = (x / unit).to_integral_value(rounding=ROUND_HALF_EVEN)
        return m * unit


def _chk(v):
    if abs(v) > MAX_EXT:
        raise NaN("overflow")
    return v


def _sin_cos(x):
    """-> (sin x, cos x), x in radians."""
    with localcontext() as c:
        c.prec = 75
        x = x % (2 * PI)                  # (exact enough: PI has 62 digits)
        if x > PI:
            x -= 2 * PI
        k = 0                             # halve until small
        while abs(x) > D("0.01"):
            x /= 2
            k += 1
        s, t, n = D(0), x, 1
        while abs(t) > D(10) ** -72:
            s += t
            t = -t * x * x / ((n + 1) * (n + 2))
            n += 2
        cs = (1 - s * s).sqrt()
        for _ in range(k):                # double back
            s, cs = 2 * s * cs, cs * cs - s * s
    return +s, +cs


def _atan(x):
    with localcontext() as c:
        c.prec = 75
        k = 0
        while abs(x) > D("0.01"):         # atan x = 2 atan(x / (1 + sqrt(1 + x^2)))
            x = x / (1 + (1 + x * x).sqrt())
            k += 1
        s, t, n = D(0), x, 1
        while abs(t) > D(10) ** -72:
            s += t / n
            t = -t * x * x
            n += 2
        s *= 2 ** k
    return +s


def rad(x, degrees):
    return x * PI / 180 if degrees else x


def unrad(x, degrees):
    return x * 180 / PI if degrees else x


def sin(x, deg=True):
    return _sin_cos(rad(x, deg))[0]


def cos(x, deg=True):
    return _sin_cos(rad(x, deg))[1]


def tan(x, deg=True):
    s, c = _sin_cos(rad(x, deg))
    if deg and abs(x) % 180 == 90:
        raise NaN("tan 90")
    return _chk(s / c)


def asin(x, deg=True):
    if abs(x) > 1:
        raise NaN("asin")
    if abs(x) == 1:
        return unrad(x * PI / 2, deg)
    return unrad(_atan(x / (1 - x * x).sqrt()), deg)


def acos(x, deg=True):
    if abs(x) > 1:
        raise NaN("acos")
    return unrad(PI / 2, deg) - asin(x, deg)


def atan(x, deg=True):
    return unrad(_atan(x), deg)


def exp(x):
    if x > 11400:
        raise NaN("overflow")
    if x < -11500:
        return D(0)
    return _chk(x.exp())


def ln(x):
    if x <= 0:
        raise NaN("ln")
    return x.ln()


def sinh(x):
    # (e^x may be out of range when half of it isn't)
    return _chk((x.exp() - (-x).exp()) / 2) if abs(x) < 11400 else _chk(D(10) ** 9999)


def cosh(x):
    return _chk((x.exp() + (-x).exp()) / 2) if abs(x) < 11400 else _chk(D(10) ** 9999)


def tanh(x):
    if abs(x) < D("1e-25"):                           # (tanh x = x - x^3/3 + ...)
        return x
    if abs(x) > 200:
        return D(1).copy_sign(x)
    a, b = exp(x), exp(-x)
    return (a - b) / (a + b)


def asinh(x):
    a = abs(x)
    with localcontext() as c:
        c.prec = 120                      # (a + sqrt(a^2+1) for tiny a)
        r = (a + (a * a + 1).sqrt()).ln() if a < D("1e40") else a.ln() + LN2
    return (+r).copy_sign(x) if x else D(0)


def acosh(x):
    if x < 1:
        raise NaN("acosh")
    with localcontext() as c:
        c.prec = 120
        r = (x + (x * x - 1).sqrt()).ln() if x < D("1e40") else x.ln() + LN2
    return +r


def atanh(x):
    if abs(x) >= 1:
        raise NaN("atanh")
    with localcontext() as c:
        c.prec = 120
        r = ((1 + x) / (1 - x)).ln() / 2
    return +r


def power(a, b):
    """a^b as the calculator defines it: an integral exponent allows any
    base; otherwise the base must be positive (0^positive is 0)."""
    if b == b.to_integral_value():
        n = int(b)
        if a == 0:
            if n < 0:
                raise NaN("0^-n")
            return D(1) if n == 0 else D(0)
        if abs(n) > 100000:
            r = (abs(a).ln() * n).exp() if abs(abs(a).ln() * n) < 11500 else None
            if r is None:
                raise NaN("overflow")
            return _chk(-r if a < 0 and n % 2 else r)
        return _chk(a ** n)
    if a < 0:
        raise NaN("neg^frac")
    if a == 0:
        if b < 0:
            raise NaN("0^-x")
        return D(0)
    e = a.ln() * b
    if e > 11400:
        raise NaN("overflow")
    return _chk(e.exp())


def root(a, b):
    """The b-th root of a; odd integer roots of negatives allowed."""
    if b == 0:
        raise NaN("0th root")
    if a < 0:
        if b != b.to_integral_value() or int(b) % 2 == 0:
            raise NaN("even root of negative")
        return -power(-a, 1 / b)
    if a == 0:
        if b < 0:
            raise NaN("0^-x")
        return D(0)
    return power(a, 1 / b)


def logy(a, b):
    """log base b of a."""
    if a <= 0 or b <= 0 or b == 1:
        raise NaN("log")
    return a.ln() / b.ln()


def fact(x):
    if x != x.to_integral_value() or x < 0 or x > 1754:
        raise NaN("fact")
    return D(math.factorial(int(x)))


def inv(x):
    if x == 0:
        raise NaN("1/0")
    return _chk(1 / x)


def sqrt(x):
    if x < 0:
        raise NaN("sqrt")
    return x.sqrt()


def log10(x):
    return ln(x) / D(10).ln()


def log2(x):
    return ln(x) / LN2


UNARY = {
    "x^2": lambda x: _chk(x * x), "x^3": lambda x: _chk(x * x * x),
    "e^x": exp, "10^x": lambda x: power(D(10), x), "2^x": lambda x: power(D(2), x),
    "1/x": inv, "sqrt": sqrt, "cbrt": lambda x: root(x, D(3)),
    "ln": ln, "log": log10, "log2": log2, "x!": fact,
    "sinh": sinh, "cosh": cosh, "tanh": tanh,
    "asinh": asinh, "acosh": acosh, "atanh": atanh,
}
TRIG = {"sin": sin, "cos": cos, "tan": tan, "asin": asin, "acos": acos, "atan": atan}
BINARY = {
    "+": lambda a, b: _chk(a + b), "-": lambda a, b: _chk(a - b),
    "x": lambda a, b: _chk(a * b),
    "/": lambda a, b: inv(b) * a if b == 0 else _chk(a / b),
    "x^y": power, "y^x": lambda a, b: power(b, a), "root": root, "logy": logy,
}


# ---- the display -----------------------------------------------------
def parse(shown):
    """A display string -> Decimal, or None for "Not a number"."""
    if shown == "Not a number":
        return None
    return D(shown.replace(",", ""))


def digits_shown(shown):
    m = shown.replace(",", "").lstrip("-").split("e")[0].replace(".", "").lstrip("0")
    return len(m)


def shown_ok(shown, ref, n, slack=D(0)):
    """Is `shown` the reference `ref` rounded to n significant digits?
    `slack` is the error allowed in the value itself (absolute), on top
    of the display's rounding; with slack 0 the display must be exactly
    the correctly rounded reference.  -> (ok, error in units of the
    display's last place)."""
    v = parse(shown)
    if v is None or ref is None:
        return (v is None) == (ref is None), None
    if ref == 0:
        return abs(v) <= slack, None
    unit = D(10) ** (ref.adjusted() - n + 1)          # the nth digit's place
    err = abs(v - ref)
    return err <= unit / 2 + slack, float(err / unit)


def fmt_float(v, n, sep=True):
    """The calculator's display of v at n digits (fmt.aii FmtValue):
    fixed while the integer part has at most n digits and a fraction
    needs at most n places; otherwise d.ddde[-]x.  Trailing zeros go."""
    if v == 0:
        return "0"
    with localcontext() as c:
        c.prec = n
        c.rounding = ROUND_HALF_EVEN
        r = +v
    sign, digs, e = r.as_tuple()
    digs = list(digs)
    while len(digs) > 1 and digs[-1] == 0:
        digs.pop()
        e += 1
    k = len(digs)
    p = k + e                                         # digits before the point
    s = "".join(map(str, digs))
    neg = "-" if sign else ""
    if 0 < p <= n:
        ip = s[:p].ljust(p, "0")
        if sep:
            ip = f"{int(ip):,}"
        return neg + ip + ("." + s[p:] if k > p else "")
    if p <= 0 and k - p <= n:
        return neg + "0." + "0" * (-p) + s
    return neg + s[0] + ("." + s[1:] if k > 1 else "") + "e" + str(p - 1)


# ---- Programmer --------------------------------------------------------
M64 = (1 << 64) - 1


def wrap(v):
    """-> v as a signed 64-bit integer."""
    v &= M64
    return v - (1 << 64) if v >> 63 else v


def idiv(a, b):
    if b == 0:
        raise NaN("/0")
    q = abs(a) // abs(b)
    return wrap(-q if (a < 0) != (b < 0) else q)


def imod(a, b):
    if b == 0:
        raise NaN("mod 0")
    r = abs(a) % abs(b)
    return wrap(-r if a < 0 else r)


def shl(a, b):
    return wrap(a << b) if 0 <= b < 64 else 0


def shr(a, b):
    return wrap((a & M64) >> b) if 0 <= b < 64 else 0


IBIN = {
    "+": lambda a, b: wrap(a + b), "-": lambda a, b: wrap(a - b),
    "x": lambda a, b: wrap(a * b), "/": idiv, "mod": imod,
    "AND": lambda a, b: wrap(a & b), "OR": lambda a, b: wrap(a | b),
    "XOR": lambda a, b: wrap(a ^ b), "NOR": lambda a, b: wrap(~(a | b)),
    "x\xaby": shl, "x\xbby": shr,
}
# precedence as the calculator documents it (engine.aii PrecTab)
IPREC = {"x": 6, "/": 6, "mod": 6, "+": 5, "-": 5, "x\xaby": 4, "x\xbby": 4,
         "AND": 3, "XOR": 2, "OR": 1, "NOR": 1}
IUN = {
    "\xab": lambda a: wrap(a << 1), "\xbb": lambda a: wrap((a & M64) >> 1),
    "RoL": lambda a: wrap(((a & M64) << 1) | ((a & M64) >> 63)),
    "RoR": lambda a: wrap(((a & M64) >> 1) | ((a & 1) << 63)),
    "2's": lambda a: wrap(-a), "1's": lambda a: wrap(~a),
    "Byte": lambda a: wrap(int.from_bytes((a & M64).to_bytes(8, "little"), "big")),
    "Word": lambda a: wrap(sum(((a & M64) >> (16 * i) & 0xFFFF) << (16 * (3 - i)) for i in range(4))),
}


def fmt_int(v, base, sep=True):
    """Programmer's display: signed decimal with commas, unsigned hex in
    groups of four, unsigned octal ungrouped."""
    if base == 10:
        s = f"{abs(v):,}" if sep else str(abs(v))
        return ("-" if v < 0 else "") + s
    u = v & M64
    if base == 8:
        return f"{u:o}"
    s = f"{u:X}"
    if sep:
        s = " ".join(reversed([s[max(0, i - 4):i] for i in range(len(s), 0, -4)]))
    return s


if __name__ == "__main__":                            # self-check against math
    import random
    random.seed(1)
    for _ in range(300):
        x = random.uniform(-50, 50)
        d = D(repr(x))
        for name, f, g in (("sin", lambda v: sin(v, False), math.sin), ("cos", lambda v: cos(v, False), math.cos),
                           ("atan", lambda v: atan(v, False), math.atan), ("sinh", sinh, math.sinh),
                           ("asinh", asinh, math.asinh), ("tanh", tanh, math.tanh)):
            a, b = float(f(d)), g(x)
            assert abs(a - b) <= 4e-15 * max(1, abs(b)), (name, x, a, b)
    assert fmt_float(D("1234567.5"), 9) == "1,234,567.5"
    assert fmt_float(D("9999800001"), 9) == "9.9998e9"
    assert fmt_float(D("1e-9"), 9) == "0.000000001" and fmt_float(D("5e-10"), 9) == "5e-10"
    assert fmt_int(-1, 16) == "FFFF FFFF FFFF FFFF" and fmt_int(-4, 10) == "-4"
    assert IUN["Byte"](0x1234) == wrap(0x3412000000000000)
    print("ref self-check ok")
