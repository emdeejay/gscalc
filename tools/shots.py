#!/usr/bin/env python3
"""shots.py -- redraw the README's screenshots (docs/*.png) from the
calculator running in GSSquared.  Needs what the tests need:

    python3 build.py --disk --disk320
    GS2_BIN=/path/to/GSSquared python3 tools/shots.py [outdir]

Each picture is the window, frame and title bar included, at 2 x 4 so
that 640 mode's tall pixels come out square.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from common import Calc, ESC          # noqa: E402
from harness.calc import DISK320   # noqa: E402

FRAME_L, FRAME_T, FRAME_R, FRAME_B = 2, 13, 2, 1     # the window frame, around its content
SX, SY = 2, 4


def screen(emu):
    """The 640x200 screen, as a gstest.screen.Screenshot."""
    return emu.screenshot()


def window(c, out, name, park=True):
    """Save the calculator's window as out/name.png."""
    f = 1 if c.screen == 640 else 2          # (320 mode: origin in its own pixels)
    if park:
        c.settled()
        c.emu.mouse.move(600 // f, 190)
        c.emu.wait(0.3)
    h0, v0 = c.origin()
    h0 *= f
    w, h = c.word("WinW"), c.word("WinH")
    x0, x1 = h0 - FRAME_L, h0 + w + FRAME_R
    y0, y1 = v0 - FRAME_T, v0 + h + FRAME_B
    screen(c.emu).crop(x0, y0, x1, y1).scale(SX, SY).save(out / f"{name}.png")
    print(f"{name}.png  {(x1 - x0) * SX} x {(y1 - y0) * SY}")


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs"
    out.mkdir(parents=True, exist_ok=True)
    c = Calc()
    try:
        c.reset("Scientific")
        c.run("p{x^2}")
        window(c, out, "scientific")

        c.reset("Programmer")
        c.run("{HEX}c0ffee")
        window(c, out, "programmer")

        c.reset("Basic")
        c.run("{Tape}1234.5*8=12+30=*2=")
        window(c, out, "tape")
        c.run("{Tape}")
        window(c, out, "basic")

        # the Mode menu, held open
        c.settled()
        b = c.b
        h0, v0 = c.origin()
        top, left, bottom, right = [k for k in b.table() if k["label"] == "Mode"][0]["rect"]
        x, y = h0 + (left + right) // 2, v0 + (top + bottom) // 2
        pop = c.emu.popup((x, y)).open()
        c.emu.mouse.move(x + 16, y + 12)
        c.emu.wait(0.4)
        window(c, out, "menu", park=False)
        c.emu.mouse.move(x, y)
        c.emu.wait(0.3)
        pop.release(settle=0.5)
        c.keys(ESC)

        c.reset("Classic")
        c.run("355/113=")
        window(c, out, "classic")
    finally:
        c.close()
    c = Calc(DISK320, mode=320)
    try:
        c.reset("Programmer")
        c.run("{HEX}c0ffee")
        window(c, out, "programmer320")
    finally:
        c.close()


if __name__ == "__main__":
    main()
