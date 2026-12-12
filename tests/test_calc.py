#!/usr/bin/env python3
"""Drive the Calculator NDA in GSSquared and check what it displays.

Needs build/calc.po and build/calc.map (python3 build.py --disk) and
GS2_BIN pointing at a GSSquared built with
harness/gssquared-mouseevent.patch (see the README).

    python3 tests/test_calc.py [-k substring]

Each case is a script of typed keys, with {label} meaning "click the
button labelled label" in whatever mode the calculator is in,
{Mode>Item} meaning "choose Item from the Mode pop-up menu", {bit:n}
"click bit n of Programmer's bit field" and CMD ("\\x11") holding
Open-Apple for the next key.  After the cases, CHECKS look at what
the display text can't show: pixels and indicator flags.  Every key
and click waits until the NDA has handled it before the next one.
"""
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harness.session import open_calculator, reopen, shot  # noqa: E402
from harness.calc import CalcProbe, Buttons, screen_bytes  # noqa: E402
from harness.trace import Syms, find_base                  # noqa: E402

DEL = "\x7f"
ESC = "\x1b"            # clears in every mode ("c" is a digit in hex)
CMD = "\x11"            # Emu.type: hold Open-Apple for the next character
COPY, PASTE = CMD + "c", CMD + "v"

# (name, script, expected display[, expected expression line])
# A script starting with "!" runs as-is; otherwise the calculator is
# cleared first (Esc twice: C, then AC).
CASES = [
    # ---- Basic ------------------------------------------------------
    ("zero", "", "0"),
    ("digits", "1234567", "1,234,567"),
    ("nine-digit-cap", "12345678901", "123,456,789"),
    ("precedence", "2+3*4=", "14", "2+3x4 ="),
    ("left-assoc", "10-4-3=", "3"),
    ("divide", "1/3=", "0.333333333"),
    ("decimal-cancel", ".1+.2-.3=", "0"),
    ("repeat-equals", "2+3==", "8"),
    ("percent-of-addend", "200+10%=", "220"),
    ("percent-alone", "50%", "0.5"),
    ("op-replace", "6+*2=", "12"),
    ("backspace", "1234" + DEL + DEL, "12"),
    ("negate", "5n", "-5"),
    ("negate-click", "5{+/-}", "-5"),
    ("div-zero", "1/0=", "Not a number"),
    ("recover", "!7", "7"),
    ("big-fits", "9999*99999=", "999,890,001"),
    ("big-sci", "99999*99999=", "9.9998e9"),
    ("tiny", ".0000001/1000=", "1e-10"),
    ("chain-equals-new", "2+3=4", "4"),
    ("result-reuse", "2+3=*2=", "10"),
    ("click-add", "{7}{+}{8}{=}", "15"),
    ("lead-zeros", "0.000000001", "0.000000001"),       # leading zeros aren't digits
    ("lead-zeros-cap", "0.00000000123", "0.000000001"),
    ("lead-zeros-bs", "0.000000001" + DEL + DEL + "5", "0.00000005"),
    ("op-replace-prec", "2+3+*4=", "14", "2+3x4 ="),    # the + it replaced had reduced 2+3
    ("op-replace-lower", "2*3*+4=", "10", "2x3+4 ="),
    ("paste-exp-basic", "99999*99999=" + COPY + ESC + ESC + PASTE, "9.9998e9"),
    ("paste-ninth-digit", "1/9=" + COPY + ESC + ESC + PASTE, "0.111111111"),
    ("pct-repeat-new", "100+15%=150=", "172.5", "150+15% ="),  # Apple's own example
    ("pct-repeat", "100+15%==", "132.25", "115+15% ="),
    ("rpn-paste-replaces", "8" + COPY + ESC + ESC + "{RPN}2\r3+7" + PASTE + "+", "13"),
    ("rpn-basic-swap", "8\r2(-", "-6"),                 # ( is x<>y in Basic too
    ("rpn-off-again", "!{RPN}", "-6"),
    ("rpn-after-error", "1/0={RPN}7+", "7"),
    ("rpn-off-error", "!{RPN}", "7"),
    ("sep-off", "{1,000}1234567", "1234567"),
    ("sep-on", "!{1,000}", "1,234,567"),
    # ---- Scientific --------------------------------------------------
    ("to-sci", "!{Mode>Scientific}", "1,234,567"),               # switching modes keeps the value
    ("pow", "2^10=", "1,024", "2^10 ="),
    ("pow-frac", "2^0.5=", "1.414213562373095"),
    ("pow-click", "2{x^y}10=", "1,024"),
    ("square", "7{x^2}", "49"),
    ("cube", "3{x^3}", "27"),
    ("sqrt", "2{sqrt}", "1.414213562373095"),
    ("cbrt", "27{cbrt}", "3"),
    ("root", "27{root}3=", "3"),
    ("inverse", "4{1/x}", "0.25"),
    ("fact", "10{x!}", "3,628,800"),
    ("fact-big", "170{x!}", "7.257415615307999e306"),
    ("exp", "1{e^x}", "2.718281828459045"),
    ("ten-x", "3{10^x}", "1,000"),
    ("ln", "{e}{ln}", "1"),
    ("log", "1000{log}", "3"),
    ("sin-deg", "30{sin}", "0.5"),
    ("cos-deg", "90{cos}", "0"),
    ("tan-deg", "45{tan}", "1"),
    ("asin-deg", "1{2nd}{sin}", "90"),         # (2nd layer: sin key is asin)
    ("second-off", "!{2nd}{AC}{AC}30{sin}", "0.5"),
    ("pi", "{\u03c0}", "3.141592653589793"),
    ("euler", "{e}", "2.718281828459045"),
    ("parens", "2*(3+4)=", "14"),
    ("parens-implicit", "2(3+4)=", "14"),
    ("parens-auto-close", "(1+2*(3+4=", "15"),
    ("parens-adjacent", "2(3)(4)=", "24", "2x(3)x(4) ="),
    ("parens-then-digit", "3(4)5=", "60", "3x(4)x5 ="),
    ("parens-neg", "2+(-3)=", "-1", "2+(-3) ="),
    ("parens-empty", "6/()=", "1", "6/(6) ="),          # ")" refused: as 6/=
    ("repeat-auto-close", "2+(3==", "8", "5+3 ="),
    ("repeat-last-step", "2+3*4==", "26", "14+12 ="),
    ("repeat-last-step-p", "2+(3*4)==", "26", "14+12 ="),
    ("ee", "1{EE}3=", "1,000"),
    ("memory", "5{m+}3{m+}{AC}{mr}", "8"),
    ("memory-modes", "{mc}5{m+}{Mode>Programmer}{Mode>Basic}{Mode>Scientific}" + ESC + "{mr}{mc}", "5"),
    ("memory-clear", "!{mc}{AC}{mr}", "0"),
    ("mr-paren", "5{m+}{AC}{mr}(2)={mc}", "10", "5x(2) ="),
    ("sinh", "0{sinh}", "0"),
    ("sinh-neg", "100n{sinh}", "-1.344058570908068e43"),
    ("sinh-huge", "11357{sinh}", "9.580782467129711e4931"),  # (exact: ...7128: SANE's exp)
    ("cosh-huge", "11357{cosh}", "9.580782467129711e4931"),
    ("asinh-huge", "1{EE}999{x^2}{x^2}{2nd}{sinh}{2nd}", "9,201.823178784766"),
    ("atanh-near-minus1", "2^64={1/x}-1={2nd}{tanh}{2nd}", "-22.52728336819822"),
    ("odd-root-big", "8n{root}32769=", "-1.000063459596608"),
    ("root-zeroth", "0{root}0=", "Not a number"),
    ("logy-base-zero", "2{2nd}{ln}0={2nd}", "Not a number"),   # (2nd works in error)
    ("second-released", "1{sinh}", "1.175201193643801"),
    ("neg-zero-fact", "0={+/-}{x!}", "1"),
    ("neg-zero-root", "0={+/-}{root}2=", "0"),
    ("ee-sign-back", "2{EE}{+/-}" + DEL + "3=", "2,000"),
    ("paste-exp-4", "10^1001=" + COPY + ESC + ESC + PASTE, "1e1001"),
    ("paste-error-refused", "1/0=" + COPY + ESC + ESC + "5" + PASTE + "6", "56"),
    ("pct-no-overflow", "10^2467={m+}{AC}{mr}+{mr}%={mc}", "1e4932"),
    ("paste-neg-after-exp", "5n" + COPY + ESC + ESC + "1{EE}2" + PASTE, "-5"),
    ("rad-mode", "{Rad}{\u03c0}{sin}", "0"),
    ("deg-mode", "{Rad}30{sin}", "0.5"),     # (the Rad key reads Deg in Rad mode)
    ("sci-percent", "200+10%=", "220"),
    # ---- Programmer --------------------------------------------------
    ("to-prog", "!{Mode>Programmer}", "220"),
    ("prog-dec", "255", "255"),
    ("prog-hex", "{HEX}ff", "FF"),
    ("prog-and", "{HEX}ff{AND}f=", "F"),
    ("prog-or", "{HEX}f0{OR}f=", "FF"),
    ("prog-xor", "{HEX}ff{XOR}f=", "F0"),
    ("prog-shl", "{HEX}1{\xab}", "2"),
    ("prog-shly", "{HEX}1{x\xaby}10=", "1 0000"),
    ("prog-twos", "{DEC}1{2's}", "-1"),
    ("prog-ones-hex", "{HEX}0{1's}", "FFFF FFFF FFFF FFFF"),
    ("prog-byte-swap", "{HEX}1234{Byte}", "3412 0000 0000 0000"),   # 64-bit flip
    ("prog-hex-click", "{HEX}{A}{B}{C}{D}{E}{F}", "AB CDEF"),
    ("prog-div", "{DEC}17/5=", "3"),
    ("prog-mod", "{DEC}17{mod}5=", "2"),
    ("prog-oct", "{OCT}777", "777"),
    ("prog-oct-dec", "{OCT}777{DEC}", "511"),
    ("prog-ff-key", "{HEX}{FF}", "FF"),
    ("prog-hex-typed", "{HEX}cafe", "CAFE"),
    ("prog-esc-clears", "!" + ESC + ESC, "0"),
    ("prog-overflow-wrap", "{HEX}ffffffffffffffff+1=", "0"),
    ("prog-div-zero", "{DEC}1/0=", "Not a number"),
    ("prog-min-to-sci", "{HEX}8000000000000000{Mode>Scientific}", "-9.223372036854776e18"),
    ("sci-min-to-prog", "!{Mode>Programmer}", "8000 0000 0000 0000"),
    ("sci-big-to-prog", "{DEC}{Mode>Scientific}1{EE}20{Mode>Programmer}",
     "7,766,279,631,452,241,920"),                     # the low 64 bits
    ("sci-negbig-to-prog", "{Mode>Scientific}0-1{EE}20={Mode>Programmer}",
     "-7766279631452241920"),                          # (too wide with separators)
    ("prog-same-base", "{DEC}5+1{DEC}2=", "17", "5+12 ="),
    ("prog-neg-entry", "{DEC}1{+/-}2=", "-12"),
    ("prog-neg-paste", "{DEC}25{+/-}" + COPY + ESC + ESC + PASTE + DEL, "-25"),   # (a value: not edited)
    ("prog-min-dec", "{HEX}8000000000000000{DEC}", "-9223372036854775808"),  # (fits)
    ("prog-oct-neg", "{OCT}1{2's}", "1777777777777777777777"),
    ("prog-rpn-bit", "{DEC}{RPN}2\r3+{bit:0}+", "4"),        # the bit edits X: no lift
    ("prog-rpn-off", "!{RPN}", "4"),
    ("paste-after-oct", "{OCT}{Mode>Basic}19" + COPY + ESC + ESC + PASTE, "19"),
    # ---- RPN ---------------------------------------------------------
    ("to-basic", "{Mode>Basic}", "0"),
    ("rpn-on", "!{RPN}", "0"),
    ("rpn-add", "3\r4+", "7"),
    ("rpn-chain", "3\r4\r5*+", "23"),
    ("rpn-sub-order", "10\r4-", "6"),
    ("rpn-off", "!{RPN}{AC}{AC}2+3=", "5"),
]

TOKEN = re.compile(r"\{([^}]*)\}|(.)", re.S)


def run_script(p, b, script):
    held = ""
    for click, ch in TOKEN.findall(script):
        if click.startswith("Mode>"):
            b.pick(*click.split(">", 1))      # {Menu>Item}: a pop-up choice
        elif click.startswith("bit:"):
            b.click_bit(int(click[4:]))
        elif click:
            b.click(click)
        elif ch == CMD:
            held = CMD
        else:
            before = p.done
            p.emu.type(held + ch)
            p.wait_done(before)
            held = ""


def _window(b, syms):
    """Global (left, top) of the window's content, and its BaseW, WinW,
    WinH."""
    h0, v0 = b.origin()
    w = [b.emu.peek_word(syms.addr(n)) for n in ("BaseW", "WinW", "WinH")]
    return h0, v0, *w


def check_display_drawn(emu, p, b, syms):
    """The big number is drawn (not just right in RAM): "8" and "1" put
    different pixels in the display, and "8" some at all."""
    h0, v0, base, _, _ = _window(b, syms)
    area = (h0 + 8, v0 + 26, h0 + base - 8, v0 + 45)
    got = {}
    for ch in "81":
        p.keys(ESC + ESC + ch)
        p.settle(quiet=2)
        got[ch] = screen_bytes(emu, *area)
    ok = got["8"] != got["1"] and any(got["8"])
    return ok, "digits drawn in the display" if ok else "display pixels don't change"


def check_indicators(emu, p, b, syms):
    """Programmer RPN with memory clear shows neither Rad nor M (the
    formatter once overwrote DrawDisplay's indicator flags)."""
    run_script(p, b, "{Mode>Programmer}")
    run_script(p, b, "{DEC}{RPN}5\r")
    p.settle(quiet=2)
    flags = emu.peek_word(syms.addr("LastFlags"))   # (as last drawn)
    run_script(p, b, "{RPN}")
    return flags == 0, f"indicator flags {flags} (want 0)"


def check_tape_redrawn(emu, p, b, syms):
    """With the tape full (24 lines), 12 more equations in another mode
    bring its ring back to the same head and count: the first mode's
    canvas, kept from before, must still see a new tape and redraw it."""
    run_script(p, b, "{Mode>Basic}" + ESC + ESC + "{Tape}")
    for _ in range(12):
        run_script(p, b, "1+1=")
    p.settle(quiet=2)
    h0, v0, base, ww, wh = _window(b, syms)
    if ww <= base:
        return False, "the tape didn't open"
    area = (h0 + base, v0 + 13, h0 + ww - 8, v0 + wh - 5)
    before = screen_bytes(emu, *area)
    run_script(p, b, "{Mode>Programmer}{DEC}")     # (Scientific + tape is too wide
    for _ in range(12):                              # to keep the window still:
        run_script(p, b, "7*7=")                     # it would redraw anyway)
    run_script(p, b, "{Mode>Basic}")
    p.settle(quiet=2)
    after = screen_bytes(emu, *area)
    run_script(p, b, "{Tape}")
    ok = before != after
    return ok, "tape redrawn" if ok else "Basic shows its old tape"


def check_paste_refused(emu, p, b, syms):
    """Paste takes one number or nothing: malformed text changes nothing
    (the entry goes on), and spaces and returns around a number are
    fine.  The text is planted in the clipboard through the handle
    PasteNumber keeps (ScrapH), over a copy of the same length."""
    run_script(p, b, "{Mode>Basic}")
    bad = []
    for text, want in [("1+2", "56"), ("1.2.3", "56"), ("1e2-3", "56"),
                       ("0xFF", "56"), (" 12\r", "12"), ("-1,234.5", "-1,234.5")]:
        p.keys(ESC + ESC)
        run_script(p, b, "1" * len(text) + COPY + PASTE)
        h = emu.peek_long(syms.addr("ScrapH")) & 0xFFFFFF
        emu.poke(emu.peek_long(h) & 0xFFFFFF, text.encode())
        p.keys(ESC + ESC)
        run_script(p, b, "5" + PASTE)
        if want == "56":
            p.keys("6")
        if p.display != want:
            bad.append(f"{text!r} -> {p.display!r}")
    return not bad, "; ".join(bad) or "malformed refused, padded taken"


def check_prog_fits(emu, p, b, syms):
    """Programmer's longest numbers are drawn whole: the number starts
    inside the display (LastX is clamped to MARGIN when it doesn't)."""
    run_script(p, b, "{Mode>Programmer}")
    bad = []
    for script in ("{HEX}8000000000000000{DEC}", "{OCT}1{2's}", "{DEC}9{2's}"):
        p.keys(ESC + ESC)
        run_script(p, b, script)
        p.settle(quiet=2)
        x = emu.peek_word(syms.addr("LastX"))
        if x <= 8:
            bad.append(f"{p.display!r} starts at {x}")
    run_script(p, b, "{DEC}")
    return not bad, "; ".join(bad) or "drawn whole"


def check_tape_lines(emu, p, b, syms):
    """"=" on a lone function goes on the tape, and an expression too long
    for a tape line keeps its end ("...", then the "=")."""
    run_script(p, b, "{Mode>Scientific}" + ESC + ESC)
    t0 = emu.peek_word(syms.addr("TapeSerial"))
    run_script(p, b, "2{sqrt}=")
    added = emu.peek_word(syms.addr("TapeSerial")) - t0
    run_script(p, b, ESC + ESC + "1111111111111111+1111111111111111=")
    head = emu.peek_word(syms.addr("TapeHead"))
    line = (head - 2) % 24
    text = emu.peek(syms.addr("TapeBuf") + 32 * line, 32).split(b"\0")[0].decode()
    ok = added == 2 and text.startswith("...") and text.endswith(" =")
    return ok, f"sqrt added {added} lines; long line {text!r}"


def check_reopen_on_screen(emu, p, b, syms):
    """Closed while wide (Scientific with the tape), reopened: the window
    is kept on the screen."""
    run_script(p, b, "{Mode>Scientific}" + CMD + "t")
    h0, v0 = b.origin()
    emu.click(h0 + 16, v0 - 8)                           # the close box
    time.sleep(1.5)
    reopen(emu)
    time.sleep(1.5)
    h0, v0 = b.origin()
    right = h0 + emu.peek_word(syms.addr("WinW"))
    run_script(p, b, CMD + "t")
    return right <= 640, f"right edge {right}"


CHECKS = [check_display_drawn, check_indicators, check_tape_redrawn, check_paste_refused,
          check_prog_fits, check_tape_lines, check_reopen_on_screen]


def main():
    flt = sys.argv[sys.argv.index("-k") + 1] if "-k" in sys.argv else ""
    emu = open_calculator()
    fails = 0
    try:
        syms = Syms(find_base(emu))
        p = CalcProbe(emu)
        b = Buttons(emu, syms, p)
        shot(emu, "test_start")
        for case in CASES:
            name, script, want = case[:3]
            if flt and flt not in name and not name.startswith(("to-", "rpn-on")):
                continue
            try:
                if script.startswith("!"):
                    run_script(p, b, script[1:])
                else:
                    p.keys(ESC + ESC)
                    run_script(p, b, script)
                got, err = p.display, ""
            except Exception as e:            # noqa: BLE001
                got, err = p.display, f" [{type(e).__name__}: {e}]"
            ok = got == want and not err
            msg = f"{'ok  ' if ok else 'FAIL'} {name:20} {script!r:28} -> {got!r}{err}"
            if got != want:
                msg += f" (want {want!r})"
            if len(case) > 3:
                e = p.expr
                if e != case[3]:
                    ok = False
                    msg += f" expr {e!r} (want {case[3]!r})"
            print(msg, flush=True)
            fails += not ok
            if not ok:
                shot(emu, f"fail_{name}")
        for check in CHECKS:
            name = check.__name__[6:]
            if flt and flt not in name:
                continue
            try:
                ok, what = check(emu, p, b, syms)
            except Exception as e:            # noqa: BLE001
                ok, what = False, f"[{type(e).__name__}: {e}]"
            print(f"{'ok  ' if ok else 'FAIL'} {name:20} {what}", flush=True)
            fails += not ok
            if not ok:
                shot(emu, f"fail_{name}")
        shot(emu, "test_end")
    finally:
        emu.close()
    print(f"{fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
