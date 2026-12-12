#!/usr/bin/env python3
"""shots.py -- redraw the README's screenshots (docs/*.png) from the
calculator running in GSSquared.  Needs what the tests need:

    python3 build.py --disk --disk320
    GS2_BIN=/path/to/GSSquared python3 tools/shots.py [outdir]

Each picture is the window, frame and title bar included, at 2 x 4 so
that 640 mode's tall pixels come out square.
"""
import struct
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from common import Calc, ESC          # noqa: E402
from harness.session import DISK320   # noqa: E402

FRAME_L, FRAME_T, FRAME_R, FRAME_B = 2, 13, 2, 1     # the window frame, around its content
SX, SY = 2, 4


def screen(emu):
    """The 640x200 screen as rows of RGB bytes."""
    tmp = ROOT / "build" / "shots" / "_screen.png"
    emu.screenshot(str(tmp))
    d = tmp.read_bytes()
    p, raw = 8, b""
    while p < len(d):
        n, kind = struct.unpack(">I4s", d[p:p + 8])
        if kind == b"IDAT":
            raw += d[p + 8:p + 8 + n]
        p += 12 + n
    raw = zlib.decompress(raw)
    return [raw[y * 1921 + 1:(y + 1) * 1921] for y in range(200)]


def save(path, rows):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    w = len(rows[0]) // 3
    body = b"".join(b"\0" + r for r in rows)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, len(rows), 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(body, 9)) + chunk(b"IEND", b""))


def window(c, out, name, park=True):
    """Save the calculator's window as out/name.png."""
    f = 1 if c.screen == 640 else 2          # (320 mode: origin in its own pixels)
    if park:
        c.settled()
        c.emu.mouse_to(600 // f, 190)
        time.sleep(0.3)
    h0, v0 = c.origin()
    h0 *= f
    w, h = c.word("WinW"), c.word("WinH")
    x0, x1 = h0 - FRAME_L, h0 + w + FRAME_R
    y0, y1 = v0 - FRAME_T, v0 + h + FRAME_B
    rows = []
    for r in screen(c.emu)[y0:y1]:
        wide = b"".join(r[x * 3:x * 3 + 3] * SX for x in range(x0, x1))
        rows += [wide] * SY
    save(out / f"{name}.png", rows)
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
        c.emu.mouse_to(x, y)
        time.sleep(0.2)
        c.emu.mouse_button(True)
        time.sleep(0.8)
        c.emu.mouse_to(x + 16, y + 12)
        time.sleep(0.4)
        window(c, out, "menu", park=False)
        c.emu.mouse_to(x, y)
        time.sleep(0.3)
        c.emu.mouse_button(False)
        time.sleep(0.5)
        c.keys(ESC)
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
