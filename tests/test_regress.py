#!/usr/bin/env python3
"""One case for every defect the 2026-12 audit and its review found, so
none comes back.  Each starts from a known state (Calc.reset) and
states what the display must show; some check more (see the lambdas).

    python3 tests/test_regress.py [-k substring]

Needs what tests/test_calc.py needs.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Calc, shot, CMD, COPY, PASTE, ESC, DEL, EV_MISS      # noqa: E402

SEP, TAPE = CMD + ",", CMD + "t"


def no_error(c):
    return None if not c.word("ErrFlag") else "in the error state"


def beeped(n=1):
    def check(c):
        got = c.beeps - c.beeps0
        return None if got == n else f"{got} beeps, expected {n}"
    return check


def expr_not(text):
    return lambda c: f"expression line {c.expr!r}" if text in c.expr else None


def stacks_empty(c):
    v = [c.word(n) for n in ("VSP", "OSP", "PPSP", "Entering")]
    return None if v == [0, 0, 0, 0] and c.word("ErrFlag") else f"VSP, OSP, PPSP, Entering = {v}"


def fits(c):
    return "drawn clipped" if c.word("DispClip") else None


# (name, mode, script, display, further checks)
CASES = [
    # a sign straight after "(": minus what follows, whatever it is
    ("neg-group", "Scientific", "2*(-(3+4))=", "-14", []),
    ("neg-pi", "Scientific", "2*(-p)=", "-6.283185307179586", []),
    ("neg-recall", "Scientific", "5{m+}" + ESC + "2*(-{mr})={mc}", "-10", []),
    ("neg-number-still", "Scientific", "2*(-3)=", "-6", []),
    ("neg-prog-group", "Programmer", "2*(-(3+4))=", "-14", []),
    # +/- and % make the shown number the operand; the operator stays
    ("op-then-neg", "Basic", "5+n*3=", "-10", []),
    ("op-then-pct", "Basic", "200+%*3=", "1,400", []),
    ("op-then-fn", "Scientific", "9+{fn:sqrt}*2=", "15", []),
    # keys that change nothing in the sum don't use up what the last key left
    ("pct-sep-repeat", "Basic", "100+15%" + SEP + SEP + "=150=", "172.5", []),
    ("pct-tape-repeat", "Basic", "100+15%" + TAPE + TAPE + "=150=", "172.5", []),
    ("pct-copy-repeat", "Basic", "100+15%" + COPY + "=150=", "172.5", []),
    ("pct-2nd-repeat", "Scientific", "100+15%{2nd}{2nd}=150=", "172.5", []),
    ("pct-rad-repeat", "Scientific", "100+15%{Rad}{Rad}=150=", "172.5", []),
    ("closed-tape-digit", "Scientific", "(4)" + TAPE + TAPE + "5=", "20", []),
    ("closed-copy-digit", "Scientific", "(4)" + COPY + "5=", "20", []),
    ("closed-mplus-digit", "Scientific", "(4){m+}5={mc}", "20", []),
    ("closed-same-mode", "Scientific", "(4)" + CMD + "2" + "5=", "20", []),
    # any value after ")" multiplies the group
    ("closed-pi", "Scientific", "(4)p=", "12.56637061435917", []),
    ("closed-recall", "Scientific", "3{m+}" + ESC + "(4){mr}={mc}", "12", []),
    ("closed-paste", "Scientific", "{scrap:5}(4)" + PASTE + "=", "20", []),
    ("closed-paste-bad", "Scientific", "{scrap:x}(4)" + PASTE + "5=", "20", [beeped(1)]),
    ("closed-paste-pow", "Scientific", "{scrap:5}(2n)^(3)" + PASTE + "=", "-40", []),
    ("closed-bad-digit", "Programmer", lambda c: (c.run("(4)"), c.key("a", expect=None), c.run("5=")), "20", []),
    ("closed-bit", "Programmer", "(4){bit:0}2=", "10", []),
    ("neg-zero-group-prog", "Programmer", "(-0(3))=", "0", []),
    ("neg-zero-del-prog", "Programmer", "(-0\x7f(3))=", "-3", []),      # ("-0" less its 0 is "-")
    ("neg-00-prog", "Programmer", "(-{00}(3))=", "0", []),
    ("neg-digits-del-prog", "Programmer", "(-12\x7f\x7f(3))=", "-3", []),
    ("no-cancel-rule", "Scientific", "0.3+0.6-0.9=", "5.421010862427522e-20", []),
    ("no-cancel-rule-2", "Scientific", "1.1+2.2-3.3=", "2.168404344971009e-19", []),
    ("whole-sum-exact", "Scientific", "2^63+1-2^63=", "1", []),
    ("base-ends-operand", "Programmer", "4{HEX}(3)={DEC}", "12", []),
    ("deep-replace", "Scientific", "2^" + "1^" * 22 + "1+^1=", "3", [no_error, beeped(1)]),
    ("deep-implicit-retry", "Scientific", "(" * 23 + "(4)56=", "4", [no_error, beeped(2)]),
    ("deep-sign-const", "Scientific", "(" * 23 + "-p5=", "-5", [no_error, beeped(1)]),
    ("deep-sign-paren", "Scientific", "(" * 23 + "-(5=", "-5", [no_error, beeped(1)]),
    ("exp-rollback-zero", "Scientific", "0n." + "0" * 20 + "e0000{fn:x!}", "1", [no_error]),
    ("refused-click-released", "Programmer",
     lambda c: (c.settled(), setattr(c, "_g0", c.grab()), c.click("FF")), "0",
     [lambda c: None if c.grab() == c._g0 else "the refused key stayed drawn pressed"]),
    ("wrap-long-group", "Scientific", "(" + "1+" * 80 + "9920){fn:sqrt}=", "100",
     [lambda c: None if c.expr.endswith("9920)) =") else f"expression line ends {c.expr[-14:]!r}"]),
    ("neg-result-expr", "Basic", "2+3=n", "-5", [lambda c: f"expression still {c.expr!r}" if "2+3" in c.expr + c.small_line() else None]),
    # memory
    ("mem-overflow", "Scientific", "9e4931{m+}{m+}" + ESC + "{mr}", "9e4931", [no_error, beeped(1)]),
    ("mem-then-group", "Scientific", "5{m+}(2)={mc}", "10", []),
    # exponent digits out of range are refused, not an error
    ("exp-too-big", "Scientific", "1e5000", "1e500", [no_error, beeped(1)]),
    ("exp-2e4932", "Scientific", "2e4932", "2e493", [no_error, beeped(1)]),     # (the largest is 1.19e4932)
    ("exp-1e4932", "Scientific", "1e4932", "1e4932", [no_error, beeped(0)]),
    ("exp-too-small", "Scientific", "1en4960", "1e-496", [no_error, beeped(1)]),
    ("exp-sign-refused", "Scientific", "1en4940n", "1e-4940", [no_error, beeped(1)]),
    ("exp-zero-ok", "Scientific", "0e4999=", "0", [no_error]),
    # sums of whole numbers are exact; 0.1+0.2-0.3 is exactly 0 in extended
    ("exact-big-sub", "Scientific", "2^64+2-2^64=", "2", []),
    ("exact-big-sub-1", "Scientific", "2^63+1-2^63=", "1", []),
    ("residue-zero", "Basic", "0.1+0.2-0.3=", "0", []),
    # an error in the middle is an error then
    ("mid-error", "Basic", "1/0+", "Not a number", []),
    ("mid-error-restart", "Basic", "1/0+7=", "7", []),
    ("mid-error-prog", "Programmer", "1/0(5=", "5", []),
    ("mid-error-prog-stacks", "Programmer", "1/0(", "Not a number", [stacks_empty]),
    ("mid-error-implicit", "Scientific", "1/(0)5", "Not a number", [stacks_empty]),
    ("mid-error-implicit-ac", "Scientific", "1/(0)5" + ESC, "0", [no_error]),
    ("mid-error-implicit-pi", "Scientific", "1/(0)p", "Not a number", [stacks_empty]),
    ("mid-error-paren", "Scientific", "(1/0+", "Not a number", []),
    ("mid-error-paren-restart", "Scientific", "(1/0+2)", "2", []),
    # operator replacement, inside a group and after "="
    ("replace-in-group", "Scientific", "2+(3+4+*5)=", "25", []),
    ("replace-after-eq", "Basic", "2+3=+*4=", "20", []),
    ("replace-long-line", "Scientific", "1+" * 80 + "*2=", "81",
     [lambda c: None if c.expr.endswith("+1+1x2 =") else f"expression line ends {c.expr[-12:]!r}",
      lambda c: None if c.tape()[-2].endswith("+1x2 =") else f"tape {c.tape()[-2:]!r}"]),
    # pending operators: the 24th is refused and the sum stands
    ("deep-pow", "Scientific", "1^" * 30 + "1=", "1", [no_error, beeped(7)]),
    ("deep-pow-value", "Scientific", "2^" * 4 + "1^" * 26 + "1=", "65,536", [no_error, beeped(7)]),
    ("deep-paren", "Scientific", "(" * 30 + "7=", "7", [no_error, beeped(6)]),
    ("deep-paren-mul", "Scientific", "(" * 21 + "2(3)=", "6", [no_error, beeped(0)]),
    ("deep-reduces", "Scientific", "2^" + "1^" * 22 + "1+1=", "3", [no_error, beeped(0)]),
    ("deep-implicit-full", "Scientific", "(" * 23 + "(4)5=", "4", [no_error, beeped(1)]),
    # paste: the whole number or nothing
    ("paste-long-basic", "Basic", "{scrap:1234567890123}" + PASTE + "+1=", "1.2345679e12", []),
    ("paste-small-basic", "Basic", "{scrap:0.0000000001}" + PASTE, "1e-10", []),
    ("paste-third-basic", "Basic", "{scrap:0.3333333333333333}" + PASTE + "*3=", "1", []),
    ("paste-neg-exp", "Scientific", "{scrap:1e-4933}" + PASTE, "1e-4933", [no_error]),
    ("paste-neg-exp-pending", "Scientific", "{scrap:1e-4933}2+" + PASTE + "=", "2", [no_error]),
    ("paste-too-big", "Scientific", "{scrap:1e4933}5" + PASTE, "5", [beeped(1)]),
    ("paste-high-byte", "Basic", lambda c: (c.set_scrap(b"\xb1"), c.run("5" + PASTE)), "5", [beeped(1)]),
    ("paste-25-digits", "Scientific", "{scrap:1234567890123456789012}" + PASTE, "1.234567890123457e21", []),
    ("paste-22-places", "Scientific", "{scrap:1.00000000000000000006}" + PASTE + "{fn:acosh}",
     "4.656612873077393e-10", []),
    ("paste-prog-overflow", "Programmer", "{scrap:9223372036854775808}7" + PASTE, "7", [beeped(1)]),
    ("paste-prog-min", "Programmer", "{scrap:-9223372036854775808}" + PASTE, "-9223372036854775808", [fits]),
    ("paste-prog-hex-full", "Programmer", "{scrap:FFFFFFFFFFFFFFFF}{HEX}" + PASTE + "{DEC}", "-1", []),
    ("paste-prog-hex-over", "Programmer", "{scrap:10000000000000000}{HEX}7" + PASTE + "{DEC}", "7", [beeped(1)]),
    ("paste-rpn-lifts", "Basic", "{scrap:8}" + CMD + "r" + "2\r3+" + PASTE + "+" + CMD + "r", "13", []),
    # Programmer entry: every digit shows (the widest lose their
    # separators to fit); decimal is signed
    ("prog-dec-19", "Programmer", "9223372036854775807", "9223372036854775807", [fits, beeped(0)]),
    ("prog-oct-22", "Programmer", "{OCT}1777777777777777777777", "1777777777777777777777", [fits]),
    ("prog-hex-16", "Programmer", "{HEX}ffffffffffffffff", "FFFF FFFF FFFF FFFF", [fits]),
    ("prog-dec-limit", "Programmer", "9223372036854775808", "922,337,203,685,477,580", [beeped(1)]),
    ("prog-dec-neg-limit", "Programmer", "922337203685477580{+/-}9", "-922337203685477580", [fits, beeped(1)]),
    ("prog-dec-min", "Programmer", "922337203685477580{+/-}8", "-9223372036854775808", [fits, beeped(0)]),
    ("prog-dec-min-sign", "Programmer", "922337203685477580{+/-}8{+/-}", "-9223372036854775808", [beeped(1)]),
    ("prog-ff-whole", "Programmer", "{HEX}" + "1" * 15 + "{FF}", "111 1111 1111 1111", [beeped(1)]),
    ("prog-00-whole", "Programmer", "{HEX}" + "1" * 15 + "{00}", "111 1111 1111 1111", [beeped(1)]),
    ("prog-ff-fits", "Programmer", "{HEX}" + "1" * 14 + "{FF}", "1111 1111 1111 11FF", [beeped(0)]),
    # the error state: only keys that start a number clear it
    ("error-bad-digit", "Programmer", "1/0={HEX}{DEC}a", "Not a number", []),
    ("error-ff-dec", "Programmer", "1/0={FF}", "Not a number", []),
    ("error-digit", "Programmer", "1/0=7", "7", []),
    ("error-bit", "Programmer", lambda c: (c.run("1/0="), c.click_bit(3, expect=EV_MISS)), "Not a number", []),
    # copying leaves the display as drawn
    ("copy-keeps-display", "Programmer", "{HEX}8000000000000000{DEC}" + COPY, "-9223372036854775808", [fits]),
    # RPN: a sign change finishes the number (HP's CHS)
    ("rpn-chs-lifts", "Basic", CMD + "r" + "5\rn3+" + CMD + "r", "-2", []),
    ("rpn-chs-typing", "Basic", CMD + "r" + "5\r3n+" + CMD + "r", "2", []),
]


def main():
    flt = sys.argv[sys.argv.index("-k") + 1] if "-k" in sys.argv else ""
    c = Calc()
    fails = 0
    try:
        for name, mode, script, want, checks in CASES:
            if flt and flt not in name:
                continue
            try:
                c.reset(mode)
                c.beeps0 = c.beeps
                if callable(script):
                    script(c)
                else:
                    c.run(script)
                got = c.display
                why = [] if got == want else [f"display {got!r}, want {want!r}"]
                why += [w for w in (chk(c) for chk in checks) if w]
                why += c.invariants()
            except Exception as e:                      # noqa: BLE001
                why = [f"{type(e).__name__}: {e}"]
            if why:
                fails += 1
                shot(c.emu, f"regress_{name}")
            print(f"{'FAIL' if why else 'ok  '} {name:22} {'; '.join(why)}", flush=True)
    finally:
        c.close()
    print(f"{fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
