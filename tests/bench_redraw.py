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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from harness.calc import open_calculator, CalcProbe, Syms, find_base, type_keys    # noqa: E402
from gstest.backend import Hang                                                    # noqa: E402


def run_to(emu, addr, what):
    try:
        n = emu.backend.run_to(addr)["cycles"]
    except Hang:
        raise AssertionError(f"{what} never reached") from None
    if n <= 0:
        # (gstest gives 0 when it could not read the registers before the run:
        # there is nothing to count from, and 0 is not a measurement)
        raise AssertionError(f"{what}: no cycle count for the run there (got {n})")
    return n


def key_cost(emu, syms, p, ch):
    """Cycles for one typed key, until DoEvent's key handling returns:
    the action, and one redraw showing the key pressed and the result.
    The release (DoRun, a few ticks later) is measured apart."""
    emu.backend.pause()
    before = p.done
    type_keys(emu, ch)
    run_to(emu, syms.addr("HandleKey"), "HandleKey")
    n = run_to(emu, syms.addr("DoEvent@key") + 6, "end of key handling")
    run_to(emu, syms.addr("DoRun@rel"), "DoRun releasing the key")
    rel = run_to(emu, syms.addr("DAAction@done"), "release drawn")
    emu.backend.resume()
    p.wait_done(before)
    return n, rel


def mode_cost(emu, syms, p, key):
    """Cycles for a Command-key mode switch: resize and full redraw."""
    emu.backend.pause()
    before = p.done
    type_keys(emu, "\x11" + key)
    run_to(emu, syms.addr("HandleKey"), "HandleKey")
    n = run_to(emu, syms.addr("DoEvent@key") + 6, "end of key handling")
    emu.backend.resume()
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
