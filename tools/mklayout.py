#!/usr/bin/env python3
"""mklayout.py -- generate src/layout.aii: window geometry and the
button tables for the Basic, Scientific and Programmer keypads.

Pure data generation (assembler source text); the build itself is gsmake.
Re-run after editing the layout below:  python3 tools/mklayout.py
"""
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "src" / "layout.aii"

MARGIN = 8          # left/right margin (px, 640 mode)
BAR_TOP, BAR_BOT = 1, 11          # mode-bar text items
DISP_TOP, DISP_BOT = 13, 45       # display panel
KEY_H, VGAP, HGAP = 14, 3, 4
TAPE_W = 176        # paper-tape panel width (incl. its left gap)

# (label, action, style[, label2, action2]) ; None = empty cell
# style: F func, D digit, O operator ; "w" suffix = spans 2 columns,
# "t" suffix = spans 2 rows
MAC_DIV, MAC_PM, MAC_SQRT, MAC_PI = "\xf7", "\xb1", "\u221a", "\u03c0"
MAC_SHL, MAC_SHR = "\xab", "\xbb"      # « »  (Shaston 8 has both, and π)

BASIC = [
    [("AC", "kAC", "F"), ("+/-", "kNeg", "F"), ("%", "kPct", "F"), ("/", "kDiv", "O")],
    [("7", "7", "D"), ("8", "8", "D"), ("9", "9", "D"), ("x", "kMul", "O")],
    [("4", "4", "D"), ("5", "5", "D"), ("6", "6", "D"), ("-", "kSub", "O")],
    [("1", "1", "D"), ("2", "2", "D"), ("3", "3", "D"), ("+", "kAdd", "O")],
    [("0", "0", "Dw"), None, (".", "kDot", "D"), ("=", "kEq", "O")],
]

SCI = [
    [("(", "kLParen", "F"), (")", "kRParen", "F"), ("mc", "kMC", "F"), ("m+", "kMPlus", "F"),
     ("m-", "kMMinus", "F"), ("mr", "kMR", "F"),
     ("AC", "kAC", "F"), ("+/-", "kNeg", "F"), ("%", "kPct", "F"), ("/", "kDiv", "O")],
    [("2nd", "kSecond", "F"), ("x^2", "kSq", "F"), ("x^3", "kCube", "F"), ("x^y", "kPow", "F"),
     ("e^x", "kExp", "F", "y^x", "kYPow"), ("10^x", "kTenX", "F", "2^x", "kTwoX"),
     ("7", "7", "D"), ("8", "8", "D"), ("9", "9", "D"), ("x", "kMul", "O")],
    [("1/x", "kInv", "F"), ("sqrt", "kSqrt", "F"), ("cbrt", "kCbrt", "F"), ("root", "kRoot", "F"),
     ("ln", "kLn", "F", "logy", "kLogY"), ("log", "kLog10", "F", "log2", "kLog2"),
     ("4", "4", "D"), ("5", "5", "D"), ("6", "6", "D"), ("-", "kSub", "O")],
    [("x!", "kFact", "F"), ("sin", "kSin", "F", "asin", "kASin"), ("cos", "kCos", "F", "acos", "kACos"),
     ("tan", "kTan", "F", "atan", "kATan"), ("e", "kEuler", "F"), ("EE", "kEE", "F"),
     ("1", "1", "D"), ("2", "2", "D"), ("3", "3", "D"), ("+", "kAdd", "O")],
    [("Rad", "kRad", "F"), ("sinh", "kSinh", "F", "asinh", "kASinh"),
     ("cosh", "kCosh", "F", "acosh", "kACosh"), ("tanh", "kTanh", "F", "atanh", "kATanh"),
     (MAC_PI, "kPi", "F"), ("Rand", "kRand", "F"),
     ("0", "0", "Dw"), None, (".", "kDot", "D"), ("=", "kEq", "O")],
]

PROG = [
    [("AND", "kAnd", "F"), ("OR", "kOr", "F"), ("XOR", "kXor", "F"),
     ("D", "kD", "D"), ("E", "kE", "D"), ("F", "kF", "D"), ("AC", "kAC", "F"), ("/", "kDiv", "O")],
    [("NOR", "kNor", "F"), (MAC_SHL, "kShl1", "F"), (MAC_SHR, "kShr1", "F"),
     ("A", "kA", "D"), ("B", "kB", "D"), ("C", "kC", "D"), ("del", "kBack", "F"), ("x", "kMul", "O")],
    [("x<<y", "kShlY", "F"), ("x>>y", "kShrY", "F"), ("RoL", "kRol", "F"),
     ("7", "7", "D"), ("8", "8", "D"), ("9", "9", "D"), ("(", "kLParen", "F"), ("-", "kSub", "O")],
    [("RoR", "kRor", "F"), ("2's", "kTwos", "F"), ("1's", "kOnes", "F"),
     ("4", "4", "D"), ("5", "5", "D"), ("6", "6", "D"), (")", "kRParen", "F"), ("+", "kAdd", "O")],
    [("Byte", "kBSwap", "F"), ("Word", "kWSwap", "F"), ("mod", "kMod", "F"),
     ("1", "1", "D"), ("2", "2", "D"), ("3", "3", "D"), ("+/-", "kNeg", "F"), ("=", "kEq", "Ot")],
    [("HEX", "kHex", "F"), ("DEC", "kDec", "F"), ("OCT", "kOct", "F"),
     ("0", "0", "Dw"), None, ("00", "k00", "D"), ("FF", "kFF", "D"), None],
]

MODES = [("Basic", BASIC, 52, 14), ("Sci", SCI, 40, 14), ("Prog", PROG, 46, 13)]

# 320 mode (PixMode swaps these in).  Shaston is twice as wide there,
# and the mode bar has no RPN toggle (Command-R still works).  Basic:
# wider keys, so the Mode pop-up fits beside Tape and 1,000.
# Programmer: wider keys so their labels fit, no bit field (64 bits
# don't fit) and no tape (the window would be wider than the screen).
BASIC3_KW = 62
PROG3_KW = 58
SHORT3 = {"x<<y": "x" + MAC_SHL + "y", "x>>y": "x" + MAC_SHR + "y",
          "Byte": "Byt", "Word": "Wrd"}     # 4-letter labels don't fit
PROG3 = [[c if c is None or c[0] not in SHORT3 else (SHORT3[c[0]],) + c[1:]
          for c in row] for row in PROG]

# The mode bar.  Left: the Mode pop-up menu; right: toggles.  These
# rectangles are estimates: FixBar (draw.aii) re-spaces the bar from
# the labels' real widths when the calculator opens.
BAR_LEFT = [("Mode", "kModeMenu", "stPop")]
BAR_RIGHT = [("RPN", "kRPN"), ("Tape", "kTape"), ("1,000", "kSep")]


def text_w(s):          # rough Shaston 8 width estimate, for bar spacing
    return 6 * len(s) + 8


labels = {}


def lab(s):
    if s not in labels:
        labels[s] = f"L{len(labels):03d}"
    return labels[s]


def act(a):
    return a if a.startswith("k") else a   # digits are literal numbers


def emit_mode(name, grid, kw, KEY_H, bar_right=BAR_RIGHT):
    rows, cols = len(grid), len(grid[0])
    width = 2 * MARGIN + cols * kw + (cols - 1) * HGAP
    keys_top = DISP_BOT + 4 + (22 if name == "Prog" else 0)    # the bit field
    height = keys_top + rows * KEY_H + (rows - 1) * VGAP + 5
    out = [f"* ---- {name}: {cols} x {rows} keys, window {width} x {height}"]
    out.append(f"Btns{name}")
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if cell is None:
                continue
            label, action, style = cell[:3]
            label2, action2 = (cell[3], cell[4]) if len(cell) > 3 else (label, action)
            spanw = 2 if "w" in style else 1
            spanh = 2 if "t" in style else 1
            top = keys_top + r * (KEY_H + VGAP)
            left = MARGIN + c * (kw + HGAP)
            bottom = top + spanh * KEY_H + (spanh - 1) * VGAP
            right = left + spanw * kw + (spanw - 1) * HGAP
            st = {"F": "stFunc", "D": "stDigit", "O": "stOp"}[style[0]]
            out.append(f"\tdc.w\t{top},{left},{bottom},{right},{act(action)},{act(action2)},"
                       f"{st},{lab(label)},{lab(label2)}")
    # mode bar
    x = MARGIN
    for label, action, style in BAR_LEFT:
        w = text_w(label) + 12
        # (a row taller than the toggles, at the top: RenderPop keeps the
        # label where it was, so its glyphs clear the outline)
        out.append(f"\tdc.w\t{BAR_TOP - 1},{x},{BAR_BOT},{x + w},{action},{action},"
                   f"{style},{lab(label)},{lab(label)}")
        x += w + 2
    x = width - MARGIN
    for label, action in reversed(bar_right):
        w = text_w(label)
        out.append(f"\tdc.w\t{BAR_TOP},{x - w},{BAR_BOT},{x},{action},{action},"
                   f"stTab,{lab(label)},{lab(label)}")
        x -= w + 2
    out.append("\tdc.w\t$FFFF")
    return out, width, height


def main():
    body, geo = [], []
    for name, grid, kw, kh in MODES:
        lines, w, h = emit_mode(name, grid, kw, kh)
        body += lines
        geo.append((name, w, h))
    lines, bw3, bh3 = emit_mode("Basic3", BASIC, BASIC3_KW, 14,
                                [b for b in BAR_RIGHT if b[1] != "kRPN"])
    body += lines
    lines, w3, h3 = emit_mode("Prog3", PROG3, PROG3_KW, 13,
                              [b for b in BAR_RIGHT if b[1] not in ("kTape", "kRPN")])
    body += lines
    hdr = [
        "*\tlayout.aii -- GENERATED by tools/mklayout.py; edit that, not this.",
        "",
        f"MARGIN\tEQU\t{MARGIN}",
        f"DispTop\tEQU\t{DISP_TOP}",
        f"DispBot\tEQU\t{DISP_BOT}",
        f"BitsTop\tEQU\t{DISP_BOT + 3}",
        f"TapeW\tEQU\t{TAPE_W}",
        "",
        "ModeW\tdc.w\t" + ",".join(str(w) for _, w, _ in geo),
        "ModeH\tdc.w\t" + ",".join(str(h) for _, _, h in geo),
        "ModeBtns\tdc.w\t" + ",".join(f"Btns{n}" for n, _, _ in geo),
        f"BasicW\tEQU\t{geo[0][1]}",
        f"Basic3W\tEQU\t{bw3}",
        f"ProgW\tEQU\t{geo[2][1]}",
        f"ProgH\tEQU\t{geo[2][2]}",
        f"Prog3W\tEQU\t{w3}",
        f"Prog3H\tEQU\t{h3}",
        "",
    ]
    # Each label is preceded by its slot number in the label atlas
    # (canvas.aii); the specials in draw.aii take the slots after these.
    strs = ["* ---- button labels: atlas slot, then a C string (MacRoman)",
            f"NLabels\tEQU\t{len(labels)}"]
    # The bit field's digits get second names.  These must be labels:
    # gsasm fixes an EQU of a label at its pass-1 address, which is
    # wrong when anything before it changes size in pass 2.
    alias = {"0": "LblBit0", "1": "LblBit1"}
    for i, (s, l) in enumerate(labels.items()):
        bs = s.encode("mac_roman")
        parts = []
        for b in bs:
            parts.append(str(b))
        strs.append(f"\tdc.w\t{i}")
        if s in alias:
            strs.append(alias[s])
        strs.append(f"{l}\tdc.b\t{','.join(parts)},0\t; {s!r}")
    OUT.write_text("\n".join(hdr + body + [""] + strs) + "\n")
    print(f"wrote {OUT}: " + ", ".join(f"{n} {w}x{h}" for n, w, h in geo + [("Basic3", bw3, bh3), ("Prog3", w3, h3)]))


if __name__ == "__main__":
    main()
