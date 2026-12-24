#!/usr/bin/env python3
"""One case for each thing the 2026-12-14 hands-on review of 0.5 found
(#gsos-development), in 640 mode and in 320 mode.

    python3 tests/test_review.py [-k substring] [--strict]

A case states what the calculator should do.  A name in OPEN is a
defect that was reproduced and not yet repaired: such a case is
expected to fail, is printed as "open", and does not fail the run.
When one of them passes the run fails, so that its name is taken out of
OPEN with the repair.  --strict counts every open case as a failure.
Fourteen were open when this file was written; all are repaired.

Where a repair is in what is drawn, the case looks at the screen: a
cut tape line is compared with the same text drawn as a line that
fits, an RPN key with the same key given that name as its label, and
the Mode menu's check marks are found in the open menu.

Some cases pin what the review took for defects and
are not (RPN's Enter is HP's: it copies x, so "45 Enter 2 Enter x" is 4).

Needs what tests/test_calc.py and tests/test_320.py need.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))
from common import Calc, shot, CMD, ESC          # noqa: E402
from harness.calc import DISK320                 # noqa: E402
from shots import screen                         # noqa: E402

RPN, TAPE = CMD + "r", CMD + "t"
MARGIN, DISP_TOP, DISP_SPLIT = 8, 13, 25         # layout.aii, equates.aii
WHITE, BLACK = b"\xff\xff\xff", b"\x00\x00\x00"
LONG_SUM = "555555555555555555555+666666666666666666+777777777777777777+888888888888888+99999999999+"

# reproduced and not yet repaired (none: all fourteen were, after 0.5.1)
OPEN = set()


# ---- pixels ---------------------------------------------------------------
def area(c, left, top, right, bottom):
    """The window's pixels, as rows of RGB, for a rectangle given in the
    layout's units (640 across in either screen mode)."""
    c.settled()
    c.emu.mouse.move(600 if c.screen == 640 else 300, 4)
    c.emu.wait(0.2)
    h0, v0 = c.origin()
    h0 *= 1 if c.screen == 640 else 2
    return [row[(h0 + left) * 3:(h0 + right) * 3] for row in screen(c.emu).rows[v0 + top:v0 + bottom]]


def ink_right(rows):
    """One past the last column with anything but black in it."""
    w = len(rows[0]) // 3
    cols = [x for x in range(w) if any(r[x * 3:x * 3 + 3] != BLACK for r in rows)]
    return cols[-1] + 1 if cols else 0


def key_rect(c, label):
    hits = [k["rect"] for k in c.b.table() if k["label"] == label]
    if not hits:
        raise KeyError(f"no key {label!r}")
    return hits[0]


def key_edges(c, label, n):
    """The n columns inside each side of a key, every row of it."""
    top, left, bottom, right = key_rect(c, label)
    return area(c, left, top, left + n, bottom) + area(c, right - n, top, right, bottom)


def uniform(rows):
    """Nothing drawn: every pixel the same colour."""
    return all(r == rows[0][:3] * (len(r) // 3) for r in rows)


def redraw(c):
    """Draw again (the separators off and back on)."""
    for _ in range(2):
        c.key(",", cmd=True)


# ---- the tape ---------------------------------------------------------------
def paper(c):
    """The tape's paper, edge to edge."""
    return area(c, c.word("BaseW"), DISP_TOP, c.word("WinW") - MARGIN, c.word("WinH") - 5)


def tape_empty(c):
    for name in ("TapeCount", "TapeHead"):       # (only starting up clears it)
        c.set_word(name, 0)
    c.set_word("TapeSerial", c.word("TapeSerial") + 1)


def tape_put(c, back, text):
    """Replace the text of a tape line (back = 1: the newest) and have
    the tape drawn again."""
    slot = (c.word("TapeHead") - back) % 24
    c.emu.memory.write(c.syms.addr("TapeBuf") + 32 * slot, text.encode("mac_roman") + b"\0")
    c.set_word("TapeSerial", c.word("TapeSerial") + 1)
    redraw(c)


def clear_left(rows):
    """White columns between the paper's left edge and the first ink,
    away from the rounded corners."""
    rows = rows[6:-6]
    w = len(rows[0]) // 3
    return next((x for x in range(w) if any(r[x * 3:x * 3 + 3] != WHITE for r in rows)), w)


def line_ink(c, rows, back):
    """The first inked column of one tape line's rows (back = 1: the
    newest, at the bottom), past the margin."""
    y = c.word("WinH") - 9 - 10 * (back - 1) - DISP_TOP      # its baseline (DrawTape)
    rows = rows[y - 8:y + 2]
    w = len(rows[0]) // 3
    return next((x for x in range(6, w) if any(r[x * 3:x * 3 + 3] != WHITE for r in rows)), w)


# ---- the Mode menu ------------------------------------------------------------
CHECK = 0x12                                     # the Menu Manager's check mark
ITEMS = ("Basic", "Scientific", "Programmer", "Classic", "-", "RPN")
STRIP = 28                                       # screen columns that hold an item's mark


def menu_open(c):
    """Press on the Mode box, look at the open menu, let go where the
    press was (the current mode's item: nothing is chosen).
    -> ({item: its mark in the menu's record}, {item: its row's left end, as drawn})"""
    f = 1 if c.screen == 640 else 2
    c.settled()
    h0, v0 = c.origin()
    top, left, bottom, right = key_rect(c, "Mode")
    x, y = h0 + (left + right) // 2 // f, v0 + (top + bottom) // 2
    e = c.emu
    pop = e.popup((x, y)).open()                 # (0.2 s there, pressed for 0.8)
    try:
        step = c.b._sized_menu("(none: only looked at)").item_height
        m = e.memory.pointer(e.memory.long(c.syms.addr("ModeMenuH")) & 0xFFFFFF)
        marks = {name: e.memory.byte(m + 28 + 12 * i) for i, name in enumerate(ITEMS)}
        rows = screen(e).rows
    except BaseException as err:
        pop.cancel(err)
        raise
    pop.release(settle=0.5)
    c.settled()
    x0, cur = (h0 + left // f) * f, c.mode       # (it opens with the current item over the box)
    drawn = {}
    for i, name in enumerate(ITEMS):
        t = v0 + top + (i - cur) * step
        drawn[name] = [r[x0 * 3:(x0 + STRIP) * 3] for r in rows[max(t, 0):t + step]]
    return marks, drawn


# ---- the cases --------------------------------------------------------------
def rad_indicator(toggle):
    """The Rad indicator, top left of the small line, is the same under
    a sum that fills the line as under a short one."""
    def case(c):
        c.reset("Scientific")
        c.run("{Rad}1+")
        wide = area(c, MARGIN, DISP_TOP, MARGIN + 80, DISP_SPLIT)
        w = ink_right(wide)
        if not 8 <= w <= 60:
            return f"no Rad indicator found under a short sum (ink ends at column {w})"
        want = [r[:(w + 2) * 3] for r in wide]
        c.run(ESC + ESC + LONG_SUM)
        if toggle:
            c.run("{Rad}{Rad}")
        got = area(c, MARGIN, DISP_TOP, MARGIN + w + 2, DISP_SPLIT)
        c.run(ESC + ESC + "{Rad}")
        return None if got == want else "the indicator is drawn over by the expression"
    return case


def expr_after(mode, script, want):
    def case(c):
        c.reset(mode)
        c.run(script)
        got = c.small_line()          # (as drawn: a closed group is not yet in ExprBuf)
        return None if got == want else f"expression line {got!r}, want {want!r}"
    return case


def shows(mode, script, display, expr=None, rpn=False):
    def case(c):
        c.reset(mode, rpn=rpn)
        c.run(script)
        got = c.display, c.expr
        if rpn:
            c.key("r", cmd=True)
        if got[0] != display:
            return f"display {got[0]!r}, want {display!r}"
        if expr is not None and got[1] != expr:
            return f"expression line {got[1]!r}, want {expr!r}"
    return case


def percent_full(c):
    """"%" after an operand whose text fills its buffer: the oldest text
    makes way, and the "%" is on the expression line and the tape."""
    c.reset("Scientific")
    tape_empty(c)
    c.run(TAPE + "(" + "1+" * 78 + "1)%")
    line, shown = c.small_line(), c.display
    c.run("=")
    lines = c.tape()
    c.run(TAPE)
    if shown != "0.79":
        return f"display {shown!r}, want '0.79'"
    if not line.endswith("+1+1)%"):
        return f"the expression line ends {line[-8:]!r}, want '+1+1)%'"
    if not lines[-2].endswith("+1+1)% =") or lines[-1] != "= 0.79":
        return f"the tape ends {[t[-10:] for t in lines[-2:]]!r}, want '+1+1)% =' and '= 0.79'"


def tape_line(mode, script, want):
    """The tape's line for a sum is written with the keys' own symbols."""
    def case(c):
        c.reset(mode)
        c.run(TAPE + script + "=")
        lines = c.tape()
        c.run(TAPE)
        return None if want in lines else f"tape {lines[-2:]!r}, want a line {want!r}"
    return case


def tape_margin(mode, script):
    """A short line leaves the paper's left margin white."""
    def case(c):
        c.reset(mode)
        tape_empty(c)
        c.run(TAPE + script)
        n = clear_left(paper(c))
        c.run(TAPE)
        return None if n >= 6 else f"the line is {n} from the paper's left edge, want 6 or more"
    return case


def tape_cut(mode, script, back, cut):
    """A line too wide for the paper, as drawn.  cut "..." : it loses its
    start and is drawn as "..." and its end, as much of the end as
    fits.  cut "= ": it is a result and loses only its "= ".  The paper
    is compared with the paper after that same text is put on the tape
    as a line of its own, which fits and is drawn as it is."""
    def case(c):
        c.reset(mode)
        tape_empty(c)
        c.run(TAPE + "1+1=" + script)
        line = c.tape()[-back]
        got = paper(c)
        try:
            n = clear_left(got)
            if n < 6:
                return f"{line!r} runs into the paper's left edge ({n} clear, want 6)"
            tape_put(c, back, "")
            if paper(c) == got:
                return f"{line!r} isn't drawn at all"
            if cut == "= ":
                if not line.startswith("= "):
                    return f"the line is {line!r}, not a result"
                tape_put(c, back, line[2:])
                if paper(c) != got:
                    return f"{line!r} isn't drawn as {line[2:]!r}: digits are lost, or the '= ' kept"
                tape_put(c, back, line[3:])      # (were it cut too, a digit fewer would look the same)
                if paper(c) == got:
                    return f"{line!r} is drawn without its first digit"
                return None
            # (from the shortest end up: those fit and are drawn as they
            # are; a longer one than fits is itself cut, to the same picture)
            for k in range(len(line) - 1, max(1, len(line) - 28) - 1, -1):
                tape_put(c, back, "..." + line[k:])
                if paper(c) == got:
                    break
            else:
                return f"{line!r} isn't drawn as '...' and its end"
            # (the end alone, narrower still: it is there, with more to its left)
            tape_put(c, back, line[k:])
            end = paper(c)
            n, x = line_ink(c, got, back), line_ink(c, end, back)
            if x <= n or [r[x * 3:] for r in got] != [r[x * 3:] for r in end]:
                return f"{line!r} isn't drawn as '...' and then {line[k:]!r}"
            # (as much as fits: a character more would not have.  No glyph
            # here is wider than 8, so the slack is less than that.)
            return None if n < 6 + 8 else f"'...{line[k:]}' leaves {n} clear: more of the line would fit"
        finally:
            tape_put(c, back, line)
            c.run(TAPE)
    return case


RPN_NAMES = {640: {"=": ("LblEnter", "enter"), "(": ("LblSwap", "x<>y"), ")": ("LblRoll", "roll")},
             320: {"=": ("LblEnter3", "ent"), "(": ("LblSwap3", "swp"), ")": ("LblRoll3", "rdn")}}


def key_label_word(c, label):
    """Where the key's record keeps the address of its label."""
    bank = c.syms.base & 0xFF0000
    p = bank | c.emu.memory.word(c.syms.addr("CurBtns"))
    for k in c.b.table():
        if k["label"] == label:
            return p + 14
        p += 18
    raise KeyError(f"no key {label!r}")


def rpn_labels(mode, keys):
    """In RPN the =, ( and ) keys are drawn with RPN's names (shorter
    ones in 320 mode), and the names leave the key's edges as they
    were: two screen pixels each side.  What a name looks like is taken
    from the same key outside RPN, given that name as its own label."""
    def case(c):
        n = 2 if c.screen == 640 else 4
        e = c.emu

        def face(k):
            top, left, bottom, right = key_rect(c, k)
            return area(c, left, top, right, bottom)
        c.reset(mode)
        plain = {k: face(k) for k in keys}
        edges = {k: key_edges(c, k, n) for k in keys}
        want, where = {}, {k: key_label_word(c, k) for k in keys}
        old = {k: e.memory.read(where[k], 2) for k in keys}
        try:
            for k in keys:
                sym, text = RPN_NAMES[c.screen][k]
                addr = c.syms.addr(sym)
                if c.b._cstr(addr) != text:
                    return f"{sym} is {c.b._cstr(addr)!r}, want {text!r}"
                e.memory.write(where[k], (addr & 0xFFFF).to_bytes(2, "little"))
            c.invalidate()
            redraw(c)
            for k in keys:
                top, left, bottom, right = [x["rect"] for x in c.b.table()
                                            if x["label"] == RPN_NAMES[c.screen][k][1]][0]
                want[k] = area(c, left, top, right, bottom)
        finally:
            for k in keys:
                e.memory.write(where[k], old[k])
            c.invalidate()
            redraw(c)
        for k in keys:
            text = RPN_NAMES[c.screen][k][1]
            if want[k] == plain[k]:
                return f"a key labelled {text!r} looks the same as the {k} key"
            inside = [r[n * 3:-n * 3] for r in want[k]]
            if uniform(inside[2:-2]):
                return f"a key labelled {text!r} has nothing on it"
        c.key("r", cmd=True)
        got = {k: face(k) for k in keys}
        fit = {k: key_edges(c, k, n) for k in keys}
        c.key("r", cmd=True)
        for k in keys:
            text = RPN_NAMES[c.screen][k][1]
            if got[k] == plain[k]:
                return f"the {k} key is unchanged in RPN, want {text!r} on it"
            if got[k] != want[k]:
                return f"the {k} key in RPN isn't drawn as {text!r}"
            if fit[k] != edges[k]:
                return f"the RPN name {text!r} on the {k} key reaches the key's edge"
        return None
    return case


def rpn_way_out(c):
    """With RPN on, something in the window turns it off: the RPN key
    where the mode bar has one, and the Mode menu's RPN item anywhere."""
    c.reset("Basic", rpn=True)
    try:
        if "RPN" in [k["label"] for k in c.b.table()]:
            c.click("RPN")
            if c.word("RPNOn"):
                return "clicking RPN left it on"
            c.key("r", cmd=True)
        c.pick("RPN")
        if c.word("RPNOn"):
            return "the Mode menu's RPN item left it on"
        c.pick("RPN")
        if not c.word("RPNOn"):
            return "the Mode menu's RPN item didn't turn it back on"
        return None if c.mode == 0 else "choosing RPN changed the mode"
    finally:
        if c.word("RPNOn"):
            c.key("r", cmd=True)


def rpn_menu_marks(c):
    """The Mode menu shows what is on: a check mark by the current mode
    and, when RPN is on, by RPN -- however RPN was turned on or off.
    The marks are read from the menu's record while it is open, and
    looked for on the screen."""
    def marked(drawn, cols):
        return {name: not uniform([r[cols[0] * 3:cols[1] * 3] for r in rows])
                for name, rows in drawn.items() if name != "-"}

    def want(mode, rpn):
        return {name: name == mode or (name == "RPN" and rpn) for name in ITEMS if name != "-"}

    c.reset("Basic")
    try:
        m_off, d_off = menu_open(c)
        c.key("r", cmd=True)
        m_on, d_on = menu_open(c)
        # where a mark is drawn: what differs in RPN's row, off and on
        diff = [x for x in range(STRIP) if any(a[x * 3:x * 3 + 3] != b[x * 3:x * 3 + 3]
                                               for a, b in zip(d_off["RPN"], d_on["RPN"]))]
        if not diff:
            return "RPN's item is drawn the same with RPN off and on (Command-R): no check mark"
        cols = diff[0], diff[-1] + 1
        other = [n for n in ("Basic", "Scientific", "Programmer") if d_off[n] != d_on[n]]
        if other:
            return f"turning RPN on changed the mark of {other}"
        seen = [("off", False, m_off, d_off), ("on, by Command-R", True, m_on, d_on)]
        c.pick("RPN")
        if c.word("RPNOn"):
            return "the Mode menu's RPN item left it on"
        seen.append(("off, by the menu", False) + menu_open(c))
        c.pick("RPN")
        if not c.word("RPNOn"):
            return "the Mode menu's RPN item didn't turn it on"
        seen.append(("on, by the menu", True) + menu_open(c))
        for how, rpn, marks, drawn in seen:
            w = want("Basic", rpn)
            got = {n: marks[n] == CHECK for n in w}
            if got != w:
                return f"RPN {how}: the menu's record marks {[n for n in got if got[n]]}"
            got = marked(drawn, cols)
            if got != w:
                return f"RPN {how}: the menu is drawn with marks by {[n for n in got if got[n]]}"
        c.key("3", cmd=True)
        marks, drawn = menu_open(c)
        w = want("Programmer", True)
        got = {n: marks[n] == CHECK for n in w}, marked(drawn, cols)
        if got != (w, w):
            return f"Programmer, RPN on: marks {[[n for n in g if g[n]] for g in got]}"
        return None
    finally:
        if c.word("RPNOn"):
            c.key("r", cmd=True)


def rpn_dimmed_in_classic(c):
    """Classic has no RPN: the Mode menu's RPN item is dimmed there (it
    can't be chosen), and is not in Basic.  Read from the item's flags
    in the menu's record while the menu is open."""
    def dimmed():
        f = 1 if c.screen == 640 else 2
        c.settled()
        h0, v0 = c.origin()
        top, left, bottom, right = key_rect(c, "Mode")
        e = c.emu
        pop = e.popup((h0 + (left + right) // 2 // f, v0 + (top + bottom) // 2)).open()
        try:
            c.b._sized_menu("(none: only looked at)")
            m = e.memory.pointer(e.memory.long(c.syms.addr("ModeMenuH")) & 0xFFFFFF)
            flags = e.memory.byte(m + 24 + 12 * ITEMS.index("RPN") + 6)
        except BaseException as err:
            pop.cancel(err)
            raise
        pop.release(settle=0.5)
        c.settled()
        return bool(flags & 0x80)
    c.reset("Basic")
    in_basic = dimmed()
    c.reset("Classic")
    in_classic = dimmed()
    rpn = c.word("RPNOn")
    c.reset("Basic")
    if in_basic:
        return "the RPN item is dimmed in Basic"
    if not in_classic:
        return "the RPN item is not dimmed in Classic"
    return None if not rpn else "RPN is on after looking at the menu in Classic"


def shift_names(c):
    c.reset("Programmer")
    have = [k["label"] for k in c.b.table()]
    missing = [k for k in ("«", "»", "x«y", "x»y") if k not in have]
    return None if not missing else f"no key named {missing}"


# (name, screens, case)
CASES = [
    ("rad-under-long-sum", (640,), rad_indicator(False)),
    ("rad-after-toggle", (640,), rad_indicator(True)),
    ("paren-kept-sci", (640,), expr_after("Scientific", "5+(6*2)", "5+(6x2)")),
    ("paren-kept-prog", (640, 320), expr_after("Programmer", "5+(6*2)", "5+(6x2)")),
    ("paren-sum-sci", (640,), shows("Scientific", "5+(6*2)-8=", "9", "5+(6x2)-8 =")),
    ("paren-sum-prog", (640, 320), shows("Programmer", "5+(6*2)-8=", "9", "5+(6x2)-8 =")),
    ("tape-long-cut", (640,), tape_cut("Scientific", "5555555555555555+5555555555555555=", 2, "...")),
    ("tape-wide-result", (640,), tape_cut("Scientific", "1111111111111111+0=", 1, "= ")),
    ("tape-short-margin", (640, 320), tape_margin("Basic", "2+3=")),
    ("tape-pi", (640,), tape_line("Scientific", "p*2", "πx2 =")),
    ("tape-percent", (640, 320), tape_line("Basic", "5*10%", "5x10% =")),
    ("tape-shift", (640,), tape_line("Programmer", "8{x«y}2", "8«2 =")),
    ("shift-key-names", (640, 320), shift_names),
    ("percent-full-operand", (640,), percent_full),
    ("percent-of-result", (640, 320), expr_after("Basic", "10=%", "10%")),
    ("percent-of-result-is", (640, 320), shows("Basic", "10=%", "0.1", "")),
    ("rpn-enter-fits", (640, 320), rpn_labels("Basic", ["="])),
    ("rpn-enter-fits-prog", (640, 320), rpn_labels("Programmer", ["="])),
    ("rpn-swap-roll-fit", (640, 320), rpn_labels("Programmer", ["(", ")"])),
    ("rpn-way-out", (640, 320), rpn_way_out),
    ("rpn-menu-marks", (640, 320), rpn_menu_marks),
    ("rpn-dimmed-in-classic", (640,), rpn_dimmed_in_classic),
    # RPN as HP has it: Enter copies x, so a second Enter is a second operand
    ("rpn-enter-once", (640, 320), shows("Basic", "45\r2*", "90", rpn=True)),
    ("rpn-enter-twice", (640, 320), shows("Basic", "45\r2\r*", "4", rpn=True)),
    ("rpn-percent-of-y", (640, 320), shows("Basic", "100\r34%", "34", rpn=True)),
    ("rpn-percent-twice", (640, 320), shows("Basic", "100\r34\r%", "11.56", rpn=True)),
    ("rpn-chs-enter-add", (640, 320), shows("Basic", "55\rn\r+", "-110", rpn=True)),
]


def main():
    args = sys.argv[1:]
    flt = args[args.index("-k") + 1] if "-k" in args else ""
    strict = "--strict" in args
    fails = still_open = 0
    for scr in (640, 320):
        todo = [(n, f) for n, screens, f in CASES if scr in screens and (not flt or flt in n)]
        if not todo:
            continue
        c = Calc() if scr == 640 else Calc(DISK320, mode=320)
        try:
            for name, case in todo:
                # (one name per screen when a case runs on both)
                both = len(next(s for n, s, _ in CASES if n == name)) > 1
                full = f"{name}-{scr}" if both else name
                try:
                    why = case(c)
                    why = [why] if why else []
                    why += c.invariants()
                except Exception as e:                      # noqa: BLE001
                    why = [f"{type(e).__name__}: {e}"]
                    try:
                        c.clear()
                    except Exception:                       # noqa: BLE001
                        pass
                known = full in OPEN
                if why and known and not strict:
                    still_open += 1
                    word = "open"
                elif why:
                    fails += 1
                    word = "FAIL"
                    shot(c.emu, f"review_{full}")
                elif known:
                    fails += 1
                    word, why = "FAIL", ["it passes now: take it out of OPEN"]
                else:
                    word = "ok  "
                print(f"{word} {full:26} {'; '.join(why)}", flush=True)
        finally:
            c.close()
    print(f"{fails} failure(s), {still_open} known defect(s) still open")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
