#!/usr/bin/env python3
"""How much work does the calculator do per key and per mode switch?

    python3 tests/bench_redraw.py

All figures are 65816 CPU cycles, from the emulator's cycle counter
between two breakpoints.  At 2.8 MHz, 100,000 cycles take about 36 ms
(a little more where the code touches slow memory, such as the screen);
an accelerator divides that.

Key: from HandleKey's entry until DoEvent's key handling returns (the
action, and one redraw showing the result and the key pressed).
"release" is the redraw a few ticks later that lets the key up; it
happens while the machine is otherwise idle.

Mode switch: Command-1/2/3, from HandleKey's entry until DoEvent's key
handling returns: the window is resized and the mode's canvas brought
up to date and copied.  The first visit to a mode draws all of it.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harness.session import open_calculator                 # noqa: E402
from harness.calc import CalcProbe                 # noqa: E402
from harness.trace import Syms, find_base                   # noqa: E402


def run_to(emu, addr, what):
    try:
        return emu.until_pc(addr)["cycles"]
    except TimeoutError:
        raise AssertionError(f"{what} never reached") from None


def key_cost(emu, syms, p, ch):
    """Cycles for one typed key, until DoEvent's key handling returns:
    the action, and one redraw showing the key pressed and the result.
    The release (DoRun, a few ticks later) is measured apart."""
    emu.pause()
    before = p.done
    emu.type(ch)
    run_to(emu, syms.addr("HandleKey"), "HandleKey")
    n = run_to(emu, syms.addr("DoEvent@key") + 6, "end of key handling")
    run_to(emu, syms.addr("DoRun@rel"), "DoRun releasing the key")
    rel = run_to(emu, syms.addr("DAAction@done"), "release drawn")
    emu.resume()
    p.wait_done(before)
    return n, rel


def mode_cost(emu, syms, p, key):
    """Cycles for a Command-key mode switch: resize and full redraw."""
    emu.pause()
    before = p.done
    emu.type("\x11" + key)
    run_to(emu, syms.addr("HandleKey"), "HandleKey")
    n = run_to(emu, syms.addr("DoEvent@key") + 6, "end of key handling")
    emu.resume()
    p.wait_done(before)
    return n


def main():
    emu = open_calculator()
    try:
        syms = Syms(find_base(emu))
        p = CalcProbe(emu)
        rows = []
        for n, mode in enumerate(("Basic", "Sci", "Prog")):
            rows.append((f"{mode}: switch to mode (cmd-{n + 1})", mode_cost(emu, syms, p, str(n + 1)), None))
            p.keys("\x1b\x1b")
            for label, ch in (("first digit (AC->C)", "7"), ("next digit", "8"),
                              ("operator", "+"), ("digit", "9"), ("= (C->AC)", "=")):
                rows.append((f"{mode}: {label}",) + key_cost(emu, syms, p, ch))
        for n, mode in enumerate(("Basic", "Sci", "Prog")):
            rows.append((f"{mode}: switch to mode again", mode_cost(emu, syms, p, str(n + 1)), None))
        print(f"{'case':38} {'cycles':>12} {'release':>15}")
        for name, tot, fl in rows:
            print(f"{name:38} {tot:>12,} {'' if fl is None else f'{fl:,}':>15}")
    finally:
        emu.close()


if __name__ == "__main__":
    main()
