#!/usr/bin/env python3
"""mkglyphs.py -- generate src/glyphs.aii: the calculator's large display
font, as a 640-mode (2 bits/pixel) pixel strip that the NDA blits glyph
by glyph with QuickDraw II's PPToPort.

The glyphs are original: each is a few strokes (lines and elliptical
arcs) in "visual units", rasterized for the 640-mode pixel aspect
(a pixel is ~0.42 as wide as it is tall), so the digits look right on a
real screen.  1 unit = 1 scan line.

    python3 tools/mkglyphs.py [--png preview.png]
"""
import math
import struct
import sys
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "src" / "glyphs.aii"

ASPECT = 0.4167      # pixel width / pixel height in 640 mode
ROWS = 18            # cap height 15 rows + 3 for the comma's tail
HALF = 0.62          # stroke half-width (units)
ON = 3               # pixel value for ink (white); paper is 0 (black)


def arc(cx, cy, rx, ry, a0, a1, n=48):
    """Points along an ellipse from angle a0 to a1 (degrees, y up)."""
    pts = []
    for i in range(n + 1):
        t = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((cx + rx * math.cos(t), cy - ry * math.sin(t)))
    return pts


def ell(cx, cy, rx, ry):
    return arc(cx, cy, rx, ry, 0, 360, 72)


def dot(cx, cy, r=0.85):
    return ("dot", cx, cy, r)


# glyph: (advance_px, [strokes]); a stroke is a polyline (list of points)
# or ("dot", cx, cy, r).
G = {}
G["0"] = (18, [ell(3.75, 7.5, 2.55, 6.75)])
G["1"] = (18, [[(2.0, 3.0), (4.3, 0.9), (4.3, 14.3)]])
G["2"] = (18, [arc(3.75, 4.4, 2.6, 3.55, 165, -25) + [(1.05, 14.3), (6.55, 14.3)]])
G["3"] = (18, [arc(3.6, 4.0, 2.4, 3.15, 150, -90),
               arc(3.6, 10.75, 2.85, 3.55, 90, -150)])
G["4"] = (18, [[(5.3, 14.3), (5.3, 0.9), (0.95, 10.3), (6.75, 10.3)]])
G["5"] = (18, [[(6.2, 0.9), (1.85, 0.9), (1.45, 6.9)],
               arc(3.7, 10.0, 2.85, 4.3, 128, -150)])
G["6"] = (18, [ell(3.75, 10.2, 2.6, 4.1),
               arc(7.6, 10.2, 6.45, 9.3, 105, 180, 24)])
G["7"] = (18, [[(0.95, 0.9), (6.6, 0.9), (2.7, 14.3)]])
G["8"] = (18, [ell(3.75, 4.0, 2.15, 3.1), ell(3.75, 10.85, 2.7, 3.45)])
G["9"] = (18, [ell(3.75, 4.8, 2.6, 4.1),
               arc(-0.1, 4.8, 6.45, 9.3, 0, -75, 24)])
G["."] = (8, [dot(1.6, 13.6)])
G[","] = (8, [dot(1.6, 13.6), [(2.2, 13.8), (1.0, 16.6)]])
G["-"] = (12, [[(0.9, 8.6), (4.0, 8.6)]])
G["+"] = (14, [[(0.8, 8.6), (4.8, 8.6)], [(2.8, 6.0), (2.8, 11.2)]])
G[" "] = (8, [])
G["e"] = (15, [arc(3.0, 10.1, 2.15, 4.1, 0, 320), [(0.85, 10.1), (5.15, 10.1)]])
G["E"] = (16, [[(5.5, 0.9), (1.2, 0.9), (1.2, 14.3), (5.6, 14.3)], [(1.2, 7.5), (5.0, 7.5)]])
G["A"] = (18, [[(0.8, 14.3), (3.75, 0.9), (6.7, 14.3)], [(1.85, 9.6), (5.65, 9.6)]])
G["B"] = (17, [[(1.2, 0.9), (1.2, 14.3)],
               [(1.2, 0.9), (4.0, 0.9)] + arc(4.0, 4.05, 2.0, 3.15, 90, -90) + [(1.2, 7.2)],
               [(1.2, 7.2), (4.2, 7.2)] + arc(4.2, 10.75, 2.3, 3.55, 90, -90) + [(1.2, 14.3)]])
G["C"] = (17, [arc(4.0, 7.5, 3.0, 6.75, 42, 318)])
G["D"] = (18, [[(1.2, 0.9), (1.2, 14.3)],
               [(1.2, 0.9), (3.3, 0.9)] + arc(3.3, 7.6, 3.3, 6.7, 90, -90) + [(1.2, 14.3)]])
G["F"] = (16, [[(5.7, 0.9), (1.2, 0.9), (1.2, 14.3)], [(1.2, 7.4), (5.0, 7.4)]])
G["N"] = (19, [[(1.2, 14.3), (1.2, 0.9), (6.5, 14.3), (6.5, 0.9)]])
G["o"] = (15, [ell(3.0, 10.1, 2.2, 4.1)])
G["t"] = (10, [[(1.9, 2.6), (1.9, 13.2)] + arc(3.0, 13.2, 1.1, 1.1, 180, 270, 8),
               [(0.7, 6.0), (3.6, 6.0)]])
G["a"] = (15, [ell(2.9, 10.6, 2.0, 3.65), [(4.95, 6.2), (4.95, 14.3)]])
G["n"] = (15, [[(1.2, 6.0), (1.2, 14.3)], arc(3.1, 9.2, 1.9, 3.1, 180, 0) + [(5.0, 14.3)]])
G["u"] = (15, [[(1.2, 6.0)] + arc(3.1, 11.1, 1.9, 3.1, 180, 360), [(5.0, 6.0), (5.0, 14.3)]])
G["m"] = (20, [[(1.0, 6.0), (1.0, 14.3)], arc(2.45, 8.9, 1.45, 2.8, 180, 0) + [(3.9, 14.3)],
               arc(5.35, 8.9, 1.45, 2.8, 180, 0) + [(6.8, 14.3)]])
G["b"] = (15, [[(1.2, 0.9), (1.2, 14.3)], ell(3.3, 10.1, 2.1, 4.1)])
G["r"] = (11, [[(1.2, 6.0), (1.2, 14.3)], arc(3.4, 9.6, 2.2, 3.5, 170, 75)])


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def raster(adv, strokes):
    img = [[0] * adv for _ in range(ROWS)]
    for y in range(ROWS):
        for x in range(adv):
            ux, uy = (x + 0.5) * ASPECT, y + 0.5
            hit = False
            for s in strokes:
                if isinstance(s, tuple) and s[0] == "dot":
                    _, cx, cy, r = s
                    if math.hypot(ux - cx, uy - cy) <= r:
                        hit = True
                else:
                    for (ax, ay), (bx, by) in zip(s, s[1:]):
                        if seg_dist(ux, uy, ax, ay, bx, by) <= HALF:
                            hit = True
                            break
                if hit:
                    break
            img[y][x] = ON if hit else 0
    return img


def png(path, pix, scale_x=2, scale_y=5):
    h, w = len(pix), len(pix[0])
    rows = []
    for y in range(h):
        line = bytearray()
        for x in range(w):
            v = 255 if pix[y][x] else 30
            line += bytes([v]) * scale_x
        for _ in range(scale_y):
            rows.append(b"\x00" + bytes(line))
    raw = b"".join(rows)

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    data = (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w * scale_x, h * scale_y, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    Path(path).write_bytes(data)


def main():
    order = list(G.keys())
    strip = [[] for _ in range(ROWS)]
    table = {}
    x = 0
    for ch in order:
        adv, strokes = G[ch]
        g = raster(adv, strokes)
        for y in range(ROWS):
            strip[y] += g[y]
        table[ch] = (x, adv)
        x += adv
    width_px = x
    pad = (-width_px) % 4
    for y in range(ROWS):
        strip[y] += [0] * pad
    row_bytes = (width_px + pad) // 4

    out = ["*\tglyphs.aii -- GENERATED by tools/mkglyphs.py; edit that, not this.",
           "*\tLarge display font: a 640-mode pixel strip plus a per-character",
           "*\t(x offset, advance) table for ASCII $20..$7F (advance 0 = absent).",
           "",
           f"GlyH\tEQU\t{ROWS}",
           f"GlyRB\tEQU\t{row_bytes}\t\t; bytes a row",
           "",
           "GlyLoc\tdc.w\t$0080\t\t; portSCB: 640 mode",
           "\tdc.l\tGlyImg",
           "\tdc.w\tGlyRB",
           f"\tdc.w\t0,0,{ROWS},{row_bytes * 4}",
           "",
           "GlyTab"]
    for c in range(0x20, 0x80):
        off, adv = table.get(chr(c), (0, 0))
        out.append(f"\tdc.w\t{off},{adv}\t; {chr(c)!r}")
    out.append("")
    out.append("GlyImg")
    for y in range(ROWS):
        bs = []
        for i in range(row_bytes):
            b = 0
            for k in range(4):
                b = (b << 2) | strip[y][i * 4 + k]
            bs.append(f"${b:02X}")
        for i in range(0, len(bs), 16):
            out.append("\tdc.b\t" + ",".join(bs[i:i + 16]))
    # DblTab: a byte of 4 pixels -> the word of 8 pixels with each one
    # doubled (low byte = the left four), for widening a system font
    # rendered with Mac (square-pixel) proportions; see canvas.aii.
    out.append("")
    out.append("DblTab")
    words = []
    for b in range(256):
        px = [(b >> s) & 3 for s in (6, 4, 2, 0)]
        left = px[0] << 6 | px[0] << 4 | px[1] << 2 | px[1]
        right = px[2] << 6 | px[2] << 4 | px[3] << 2 | px[3]
        words.append(f"${right << 8 | left:04X}")
    for i in range(0, 256, 8):
        out.append("\tdc.w\t" + ",".join(words[i:i + 8]))
    OUT.write_text("\n".join(out) + "\n")
    print(f"wrote {OUT}: {len(order)} glyphs, {row_bytes} bytes x {ROWS} rows")
    if "--png" in sys.argv:
        p = sys.argv[sys.argv.index("--png") + 1]
        png(p, strip)
        print(f"preview {p}")


if __name__ == "__main__":
    main()
