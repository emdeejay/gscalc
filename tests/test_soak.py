#!/usr/bin/env python3
"""Soak: thousands of random keys, clicks and mode changes, with the
calculator's invariants checked throughout.

    python3 tests/test_soak.py [--seed N] [--n EVENTS] [-v]

Nothing here knows what the answer should be.  It checks what must hold
whatever was pressed:
  - every event is handled (the machine hasn't hung or crashed);
  - stack pointers, lengths and flags are in range, the display string
    is well formed for the mode and matches the error state, the number
    is drawn whole, the window is on the screen (Calc.invariants);
  - the same state always draws the same display pixels, and different
    numbers different ones;
  - what is on screen equals a redraw from scratch (no stale
    incremental drawing), every CHECK events;
  - the NDA's code and constants in memory are unchanged: only labels
    the source stores to may differ from the image at the start.
A failure prints the seed, the event number and the last events, which
replay it.
"""
import random
import re
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Calc, shot, ROOT, CMD                 # noqa: E402

CHECK = 250

# Labels written through a pointer or by the toolbox (so no store
# instruction names them), each checked by hand.
EXTRA_WRITABLE = {
    "TASKREC", "PTA", "RECTA", "SRCRECT", "QRECT", "DECREC", "DECFORM", "WINPARAMS", "WPARPOS",
    "MODEMENUBUF", "FMTBUF", "DISPSTR", "SMALLBUF", "LASTSMALL", "LASTDISP", "OPERBUF", "EXPRBUF",
    "SCRATCH", "TAPEBUF", "PBUF", "DIGSTK", "VSTK", "SAVVSTK", "PREDISP", "INTTMP",
    "CANPORT", "ATLPORT",           # our GrafPorts: QuickDraw's to write
    "WINPARAMSEND",                 # (the same address as TaskRec: the map may name it so)
}


def writable_labels():
    """Labels the source stores to: operands of store and read-modify-
    write instructions, Mov10/Zero10 destinations, SANE results."""
    out = set(EXTRA_WRITABLE)
    store = re.compile(r"^\S*\s+(sta|stz|stx|sty|inc|dec|tsb|trb|asl|lsr|rol|ror)\s+[<|>]?([A-Za-z_]\w*)", re.I)
    mov = re.compile(r"^\S*\s+Mov10\s+[^,]+,([A-Za-z_]\w*)", re.I)
    sane = re.compile(r"^\S*\s+Sane[12]\s+.*,([A-Za-z_]\w*)\s*(;.*)?$", re.I)
    ldy = re.compile(r"^\S*\s+ld[yx]\s+#([A-Za-z_]\w*)", re.I)
    srcs = list((ROOT / "src").glob("*.aii"))
    if not srcs:
        sys.exit("test_soak needs src/*.aii beside it (to know which labels are data)")
    for f in srcs:
        lines = f.read_text(encoding="mac_roman", errors="replace").splitlines()
        for i, line in enumerate(lines):
            for rx in (store, mov, sane):
                m = rx.match(line)
                if m:
                    out.add(m.group(m.lastindex if rx is not sane else 1).upper())
            m = ldy.match(line)                          # ldy #dst / jsr Zero10, PopV, Copy10
            if m and i + 1 < len(lines) and re.search(r"jsr\s+(Zero10|PopV|Copy10|MakeNaN|FormatShort|StrSync)", lines[i + 1]):
                out.add(m.group(1).upper())
    return out


def events_for(c, rng):
    """One random event: ("key", ch, cmd) | ("click", label) | ("bit", n)."""
    mode = c.mode
    k = rng.random()
    if k < 0.40:
        labels = [l for l, _, _ in c._table(("BtnsBasic", "BtnsSci", "BtnsProg")[mode]) if l != "Mode"]
        w = [0.15 if l in ("Tape", "RPN", "1,000", "AC") else 1 for l in labels]
        return ("click", rng.choices(labels, w)[0])
    if k < 0.80:
        pool = "0123456789" * 3 + ".+-*/=\r\x7f()%n" * 2 + "^!epc_xX&|~<>ho"
        if mode == 2:
            pool += "abcdef" * 2
        if rng.random() < 0.03:
            pool = "\x1b"
        return ("key", rng.choice(pool), False)
    if k < 0.90:
        return ("key", rng.choice("ccvvv,rt123"), True)
    if mode == 2:
        return ("bit", rng.randrange(64))
    return ("key", rng.choice("0123456789"), False)


def main():
    arg = lambda name, default: (sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default)
    seed, n = int(arg("--seed", 1)), int(arg("--n", 2000))
    verbose = "-v" in sys.argv
    rng = random.Random(seed)
    c = Calc()
    log, fails, seen = [], [], {}
    allowed = writable_labels()
    try:
        c.reset("Basic")
        c.snapshot()
        for i in range(n):
            ev = events_for(c, rng)
            log.append(ev)
            if verbose:
                print(i, ev, flush=True)
            try:
                if ev[0] == "key":
                    c.key(ev[1], ev[2], expect=None)
                elif ev[0] == "click":
                    c.click(ev[1])
                else:
                    c.click_bit(ev[1], expect=None if c.word('ErrFlag') else 6)
            except TimeoutError as e:
                fails.append(f"event {i} {ev}: never handled (hung or crashed); pc {c.emu.registers()['pc']:06X}"
                             f"; {e}")
                break
            bad = c.invariants()
            if bad:
                fails.append(f"event {i} {ev}: " + "; ".join(bad))
                break
            if i % 7 == 0 and not c.word("ErrFlag"):
                state = (c.mode, c.word("Base"), c.display, c.small_line(), c.word("LastFlags"),
                         c.word("UseDyn"), c.word("WinW"))
                sig = zlib.crc32(c.display_pixels())
                if seen.setdefault(state, sig) != sig:
                    fails.append(f"event {i} {ev}: the display for {state} was drawn differently before")
                    break
            if i % CHECK == CHECK - 1:
                diff = c.check_screen()
                if diff:
                    c.save_diff(str(ROOT / "build" / "shots" / f"soak_diff_{seed}.png"))
                    fails.append(f"event {i} {ev}: {diff}; state mode {c.mode} tape {c.word('TapeOn')} "
                                 f"rpn {c.word('RPNOn')} win {c.word('WinW')}x{c.word('WinH')} at {c.origin()}")
                    break
                wild = c.changed_labels() - allowed
                if wild:
                    fails.append(f"event {i}: memory changed at {sorted(wild)}")
                    break
                print(f"  {i + 1} events: mode {c.mode}, display {c.display!r}, {len(seen)} display states", flush=True)
        else:
            wild = c.changed_labels() - allowed
            if wild:
                fails.append(f"memory changed at {sorted(wild)}")
            by_sig = {}
            for state, sig in seen.items():
                by_sig.setdefault((sig, state[0], state[5], state[6]), set()).add((state[2], state[3], state[4]))
            clash = [v for v in by_sig.values() if len(v) > 1]
            if clash:
                fails.append(f"different displays drew the same pixels: {sorted(clash[0])[:3]}")
        if fails:
            shot(c.emu, f"soak_fail_{seed}")
            print(f"FAIL seed {seed}: {fails[0]}")
            print("last events:", log[-40:])
    finally:
        c.close()
    print(f"seed {seed}, {len(log)} events: {len(fails)} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
