#!/usr/bin/env python3
"""The Calculator NDA in 320 mode, under Host320 (tests/host320).

Needs build/calc320.po, build/calc320nofm.po and build/calc.map
(python3 build.py --disk320) and GS2_BIN, as tests/test_calc.py does.

    python3 tests/test_320.py [--no-nofm]

In 320 mode the calculator offers Basic and Programmer: Scientific is
dimmed in the Mode pop-up, Command-2 beeps, and opening it after
Scientific was chosen (in a 640-mode program) shows Basic.  Both have
keypads of their own there (wider keys, no RPN toggle); Programmer's has
some shorter labels, no bit field and no tape.  The second boot leaves the
Font Manager out, so the display uses the NDA's own glyphs, halved.
Screenshots land in build/shots/320_*.png.
"""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
from harness.session import (open_calculator, reopen, shot, switch_mode,          # noqa: E402
                             DISK320, DISK320_NOFM)
from harness.calc import CalcProbe, Buttons                          # noqa: E402
from harness.trace import Syms, find_base                            # noqa: E402
from test_calc import TOKEN, ESC                                     # noqa: E402

CMD = "\x11"            # Emu.type: hold Open-Apple for the next character


def run_script(p, b, script):
    """test_calc's, keeping CMD with the key it applies to."""
    held = ""
    for click, ch in TOKEN.findall(script):
        if click:
            b.click(click)
        elif ch == CMD:
            held = CMD
        else:
            before = p.done
            p.emu.type(held + ch)
            p.wait_done(before)
            held = ""

# (name, script, expected display[, expected expression line]), as in
# test_calc.py: "!" runs as-is, otherwise Esc Esc clears first.
CASES = [
    ("zero", "", "0"),
    ("digits", "1234567", "1,234,567"),
    ("precedence", "2+3*4=", "14", "2+3x4 ="),
    ("divide", "1/3=", "0.333333333"),
    ("big-sci", "99999*99999=", "9.9998e9"),
    ("negate-click", "5{+/-}", "-5"),
    ("click-add", "{7}{+}{8}{=}", "15"),
    ("click-row", "{1}{2}{3}{4}{5}{6}{7}{8}{9}{0}", "123,456,789"),
    ("click-dot", "{0}{.}{5}{x}{4}{=}", "2"),
    ("sep-off", "{1,000}1234567", "1234567"),
    ("sep-on", "!{1,000}", "1,234,567"),
    ("cmd2-refused", "!" + CMD + "2", "1,234,567"),
    ("rpn-on", "!" + CMD + "r", "1,234,567"),
    ("rpn-add", "3\r4+", "7"),
    ("rpn-off", "!" + CMD + "r{AC}{AC}2+3=", "5"),
]


# Programmer, 320 mode's keypad (test_calc.py's cases, its labels).
PROG_CASES = [
    ("to-prog", "220" + CMD + "3", "220"),
    ("prog-hex", "{HEX}ff", "FF"),
    ("prog-and", "{HEX}ff{AND}f=", "F"),
    ("prog-xor", "{HEX}ff{XOR}f=", "F0"),
    ("prog-shl", "{HEX}1{\xab}", "2"),
    ("prog-shly", "{HEX}1{x\xaby}10=", "1 0000"),
    ("prog-ones-hex", "{HEX}0{1's}", "FFFF FFFF FFFF FFFF"),
    ("prog-byte-swap", "{HEX}1234{Byt}", "3412 0000 0000 0000"),
    ("prog-hex-click", "{HEX}{A}{B}{C}{D}{E}{F}", "AB CDEF"),
    ("prog-hex-typed", "{HEX}cafe", "CAFE"),
    ("prog-mod", "{DEC}17{mod}5=", "2"),
    ("prog-oct-dec", "{OCT}777{DEC}", "511"),
    ("cmd2-refused-prog", "!" + CMD + "2", "511"),
    ("prog-rpn", "!" + CMD + "r{HEX}a\rb+", "15"),
    ("prog-rpn-off", "!" + CMD + "r", "15"),
    ("to-basic", "{DEC}99" + CMD + "1", "99"),
]


def word(emu, syms, name):
    return emu.peek_word(syms.addr(name))


def run_cases(emu, syms, p, b, cases, tag):
    fails = 0
    for case in cases:
        name, script, want = case[:3]
        mode0 = word(emu, syms, "Mode")
        beeps0 = word(emu, syms, "BeepN")
        try:
            if script.startswith("!"):
                run_script(p, b, script[1:])
            else:
                p.keys(ESC + ESC)
                run_script(p, b, script)
            got, err = p.display, ""
        except Exception as e:                # noqa: BLE001
            got, err = p.display, f" [{type(e).__name__}: {e}]"
        ok = got == want and not err
        msg = f"{'ok  ' if ok else 'FAIL'} {tag}{name:20} {script!r:28} -> {got!r}{err}"
        if got != want:
            msg += f" (want {want!r})"
        if len(case) > 3 and p.expr != case[3]:
            ok = False
            msg += f" expr {p.expr!r} (want {case[3]!r})"
        if name.startswith("cmd") and word(emu, syms, "Mode") != mode0:
            ok = False
            msg += f" Mode {word(emu, syms, 'Mode')} (want {mode0})"
        if name.startswith("cmd") and "refused" in name:      # (refused aloud, not ignored)
            got_b, kind = word(emu, syms, "BeepN") - beeps0, word(emu, syms, "EvKind")
            if got_b != 1 or kind != 3:
                ok = False
                msg += f" beeps {got_b} (want 1), event kind {kind} (want 3, refused)"
        print(msg, flush=True)
        fails += not ok
        if not ok:
            shot(emu, f"320_fail_{name}")
    return fails


def menu_left(emu, syms, b):
    """Hold the Mode pop-up open and find its left edge: the first lit
    pixel along the row of its last item, which lies over the black
    display.  -> (that x, the button's left), both physical pixels."""
    h0, v0 = b.origin()
    top, left, bottom, right = [k for k in b.table() if k["label"] == "Mode"][0]["rect"]
    x, y = h0 + (left + right) // 4, v0 + (top + bottom) // 2
    emu.mouse_to(x, y)
    time.sleep(0.2)
    emu.mouse_button(True)
    time.sleep(1.0)
    m = emu.peek_long(emu.peek_long(syms.addr("ModeMenuH")) & 0xFFFFFF) & 0xFFFFFF
    row = y + 2 * (emu.peek_word(m + 4) // emu.peek_word(m + 12))
    line = emu.peek(0xE12000 + row * 160, 160)
    px = [n for byte in line for n in (byte >> 4, byte & 15)]
    black = px[h0 + 1]
    edge = next((i for i in range(h0 + 1, 320) if px[i] != black), None)
    emu.mouse_to(x, y + 80)                              # off the menu: no choice
    time.sleep(0.3)
    emu.mouse_button(False)
    time.sleep(0.5)
    return edge, h0 + left // 2


def check(fails, ok, msg):
    print(f"{'ok  ' if ok else 'FAIL'} {msg}", flush=True)
    return fails + (not ok)


def main_session():
    emu = open_calculator(DISK320, mode=320)
    fails = 0
    try:
        syms = Syms(find_base(emu))
        p = CalcProbe(emu)
        b = Buttons(emu, syms, p)
        fails = check(fails, b.is320, "320 mode detected")
        fails = check(fails, word(emu, syms, "UseDyn") == 1, "Helvetica display font")
        fails = check(fails, word(emu, syms, "WinPW") == 138, f"window {word(emu, syms, 'WinPW')} wide (138)")
        shot(emu, "320_open")
        fails += run_cases(emu, syms, p, b, CASES, "")

        p.keys(ESC + ESC)
        run_script(p, b, "12345*678=")
        shot(emu, "320_basic")
        run_script(p, b, CMD + "t")                     # the tape
        w = word(emu, syms, "WinPW")
        fails = check(fails, w == (276 + 320) // 2, f"tape: window {w} wide (298)")
        time.sleep(1)
        shot(emu, "320_tape")
        run_script(p, b, CMD + "t")
        fails = check(fails, word(emu, syms, "WinPW") == 138, "tape off")

        # Programmer: its keypad, no bit field, no tape
        fails += run_cases(emu, syms, p, b, PROG_CASES[:1], "")
        w = word(emu, syms, "WinPW")
        fails = check(fails, w == 254, f"Programmer: window {w} wide (254)")
        labels = {k["label"] for k in b.table()}
        fails = check(fails, {"Byt", "Wrd", "x\xaby", "x\xbby", "Mode"} <= labels
                      and not {"Tape", "RPN"} & labels, "Programmer: 320 keypad")
        fails += run_cases(emu, syms, p, b, PROG_CASES[1:-1], "")
        shot(emu, "320_prog")
        run_script(p, b, CMD + "t")                     # refused
        fails = check(fails, word(emu, syms, "TapeOn") == 0
                      and word(emu, syms, "WinPW") == 254, "Programmer: no tape")
        fails += run_cases(emu, syms, p, b, PROG_CASES[-1:], "")
        fails = check(fails, word(emu, syms, "WinPW") == 138, "back in Basic")

        # The Mode pop-up: Programmer and back by mouse; Scientific dimmed.
        labels = {k["label"] for k in b.table()}
        fails = check(fails, "Mode" in labels and "RPN" not in labels, "Basic: 320 bar")
        edge, want = menu_left(emu, syms, b)            # (logical x halved)
        fails = check(fails, edge is not None and want <= edge <= want + 2,
                      f"Mode pop-up under its button: left {edge} ({want})")
        b.pick("Mode", "Programmer")
        fails = check(fails, word(emu, syms, "Mode") == 2, "Mode pop-up: Programmer")
        shot(emu, "320_pop_prog")
        b.pick("Mode", "Scientific")                    # dimmed: no change
        fails = check(fails, word(emu, syms, "Mode") == 2, "Mode pop-up: Scientific refused")
        b.pick("Mode", "Basic")
        fails = check(fails, word(emu, syms, "Mode") == 0 and p.display == "99",
                      f"Mode pop-up: Basic ({p.display!r})")

        # Tape on in Basic, then Programmer: hidden there, back after.
        run_script(p, b, CMD + "t" + CMD + "3")
        w = word(emu, syms, "WinPW")
        fails = check(fails, w == 254 and word(emu, syms, "TapeOn") == 1,
                      f"tape hidden in Programmer: window {w} (254)")
        run_script(p, b, CMD + "1")
        w = word(emu, syms, "WinPW")
        fails = check(fails, w == 298, f"tape back in Basic: window {w} (298)")
        run_script(p, b, CMD + "t")

        # Programmer is kept over a close and reopen.
        run_script(p, b, CMD + "3")
        h0, v0 = b.origin()
        emu.click(h0 + 16, v0 - 8)
        time.sleep(1.5)
        reopen(emu, 320)
        time.sleep(1)
        fails = check(fails, word(emu, syms, "Mode") == 2 and word(emu, syms, "WinPW") == 254,
                      f"reopened in Programmer (Mode {word(emu, syms, 'Mode')})")
        run_script(p, b, ESC + ESC + "12345*678=" + CMD + "1")

        # Close the window (its close box), pretend Scientific was chosen
        # meanwhile (as in a 640-mode program), and open it again.
        h0, v0 = b.origin()
        emu.click(h0 + 16, v0 - 8)                      # (320-mode frame)
        time.sleep(1.5)
        fails = check(fails, emu.peek_long(syms.addr("WinPtr")) == 0, "closed")
        emu.poke(syms.addr("Mode"), bytes([1, 0]))
        reopen(emu, 320)
        time.sleep(1)
        fails = check(fails, word(emu, syms, "Mode") == 0 and word(emu, syms, "WinPW") == 138,
                      f"reopened in Basic (Mode {word(emu, syms, 'Mode')})")
        fails = check(fails, p.display == "8,369,910", f"value kept: {p.display!r}")
        shot(emu, "320_reopen")
    finally:
        emu.close()
    return fails


def nofm_session():
    emu = open_calculator(DISK320_NOFM, mode=320)
    fails = 0
    try:
        syms = Syms(find_base(emu))
        p = CalcProbe(emu)
        b = Buttons(emu, syms, p)
        fails = check(fails, word(emu, syms, "UseDyn") == 0, "no Font Manager: own glyphs")
        fails += run_cases(emu, syms, p, b, [
            ("nofm-mul", "12345*678=", "8,369,910"),
            ("nofm-click", "{9}{-}{1}{2}{=}", "-3"),
            ("nofm-text", "1/0=", "Not a number"),
            ("nofm-prog", "0" + CMD + "3", "0"),
            ("nofm-hex", "{HEX}0{1's}", "FFFF FFFF FFFF FFFF"),
        ], "")
        shot(emu, "320_nofm_prog")
        run_script(p, b, ESC + ESC + "{DEC}" + CMD + "1")
        run_script(p, b, ESC + ESC + "12345*678=")
        shot(emu, "320_nofm")
    finally:
        emu.close()
    return fails


def switch_session():
    """The host program changes screen mode, by shutting its tools down
    and starting them again (Host320's File > Switch Mode), with
    the calculator open each time.  The Desk Manager closes it; opened
    again, it has to fit the new screen and keep what it held."""
    emu = open_calculator(DISK320, mode=320)
    fails = 0
    try:
        syms = Syms(find_base(emu))
        p = CalcProbe(emu)
        b = Buttons(emu, syms, p)
        run_script(p, b, ESC + ESC + "12345*678=" + CMD + "t")
        fails = check(fails, b.is320 and word(emu, syms, "WinPW") == 298,
                      "320 mode, Basic with the tape")

        switch_mode(emu, 320)                           # -> 640
        fails = check(fails, emu.peek_long(syms.addr("WinPtr")) == 0,
                      "closed by the switch to 640")
        reopen(emu, "host640")
        time.sleep(1.5)
        b = Buttons(emu, syms, p)
        fails = check(fails, emu.peek_long(syms.addr("WinPtr")) != 0 and not b.is320,
                      "opened again in 640 mode")
        labels = {k["label"] for k in b.table()}
        fails = check(fails, {"RPN", "Tape"} <= labels, "640 mode bar")
        fails = check(fails, p.display == "8,369,910" and word(emu, syms, "TapeOn") == 1,
                      f"value and tape kept: {p.display!r}")
        shot(emu, "switch_640")
        fails += run_cases(emu, syms, p, b, [
            ("sw640-sci", "!" + CMD + "2" + ESC + ESC + "2{x^2}{m+}", "4"),
            ("sw640-prog", "!" + CMD + "3{HEX}ff{x\xaby}4=", "FF0"),
            ("sw640-recall", "!" + CMD + "2" + ESC + ESC + "{mr}", "4"),
        ], "")
        shot(emu, "switch_640_sci")

        switch_mode(emu, 640)                           # -> 320, from Scientific
        fails = check(fails, emu.peek_long(syms.addr("WinPtr")) == 0,
                      "closed by the switch to 320")
        reopen(emu, 320)
        time.sleep(1.5)
        b = Buttons(emu, syms, p)
        fails = check(fails, emu.peek_long(syms.addr("WinPtr")) != 0 and b.is320,
                      "opened again in 320 mode")
        fails = check(fails, word(emu, syms, "Mode") == 0 and word(emu, syms, "WinPW") == 298,
                      f"Basic with the tape (Mode {word(emu, syms, 'Mode')}, "
                      f"window {word(emu, syms, 'WinPW')})")
        fails = check(fails, p.display == "4" and word(emu, syms, "MemFlag") == 1,
                      f"value and memory kept: {p.display!r}")
        fails += run_cases(emu, syms, p, b, [
            ("sw320-click", "{9}{-}{1}{2}{=}", "-3"),
            ("sw320-prog", "!" + CMD + "3{HEX}1{x\xaby}10=", "1 0000"),
        ], "")
        shot(emu, "switch_320")
    finally:
        emu.close()
    return fails


def main():
    fails = main_session()
    if "--no-switch" not in sys.argv:
        fails += switch_session()
    if "--no-nofm" not in sys.argv:
        fails += nofm_session()
    print(f"{fails} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
