# Calculator — an Apple IIgs New Desk Accessory

A calculator desk accessory for GS/OS System 6 that works like the
present-day macOS Calculator: Basic, Scientific and Programmer modes, RPN,
a paper tape, and keyboard entry. It is written in 65816 assembly and built
with the [gsasm](https://github.com/emdeejay/gsasm) toolchain (AsmIIgs,
LinkIIgs and RezIIgs, driven by an MPW makefile).

![Scientific mode](docs/scientific.png)

| Basic | Programmer | The Mode menu |
| --- | --- | --- |
| ![Basic mode](docs/basic.png) | ![Programmer mode](docs/programmer.png) | ![The Mode pop-up menu](docs/menu.png) |

## Features

- **Basic, Scientific and Programmer modes**, from the Mode pop-up menu or
  ⌘1 / ⌘2 / ⌘3. Switching modes keeps the current value.
- **Algebraic entry** with operator precedence, parentheses (implicit ×
  before and after a group, `(-` for a negative number or group, and open
  parentheses closed automatically at `=`), repeat-equals, operator
  replacement (`6 + × 2 =` is 12), macOS-style `%`, and an expression line
  above the result. Up to 23 operators and brackets can be pending; one
  more is refused with a beep.
- **RPN** (the RPN button, or ⌘R) with an X/Y/Z/T stack; the `=`, `(` and `)`
  keys become enter, x⇄y and roll.
- **Scientific:** x², x³, xʸ, eˣ, 10ˣ, 1/x, √, ∛, ʸ√x, ln, log, x!, sin, cos,
  tan and their hyperbolics, π, e, EE, Rand, memory keys (mc m+ m− mr),
  Rad/Deg, and a 2nd layer (yˣ, 2ˣ, logᵧ, log₂, asin/acos/atan,
  asinh/acosh/atanh). All in SANE extended precision, shown to 16
  significant digits.
- **Programmer:** 64-bit integers in HEX/DEC/OCT, AND OR XOR NOR, shifts
  (« ») and rotates, x«y, x»y, two's and one's complement, byte and word
  flip, mod. The bit field shows the value's 64 bits; click a bit to toggle it.
- **Paper tape** (the Tape button, or ⌘T) listing each calculation.
- **Thousands separators** (the 1,000 button, or ⌘,).
- **Copy and Paste** (⌘C / ⌘V, or the Edit menu) as plain text through the
  Scrap Manager. A pasted number arrives whole, with all its digits,
  whatever the mode shows; text that isn't one number, or is one the mode
  can't hold, is refused with a beep and changes nothing. (So is a number
  of more than 27 significant digits that falls so near the boundary
  between two extended values that those 27 can't say which it rounds to:
  about one such number in a hundred million.)
- Errors (divide by zero, domain errors, overflow) show "Not a number" as
  soon as they happen; the next digit starts over. A key that would take
  the number being typed out of range (an exponent past e4932, a 20th
  decimal digit in Programmer) is refused with a beep instead.
- Closing the window keeps the value, mode, memory and tape until the next
  restart.
- **320 mode:** opened from a program that runs in 320 mode (a paint
  program or a game, say), the calculator offers Basic and Programmer,
  from the Mode menu or ⌘1 / ⌘3. Scientific's keypad doesn't fit a
  320-pixel screen, so it is dimmed in the menu and ⌘2 beeps. Both keypads
  have wider keys, and the mode bar has no RPN toggle, to make room for
  the Mode menu: ⌘R still switches RPN on and off. Programmer uses `Byt` and
  `Wrd` for the labels that still don't fit, and has no bit field, since 64 bits don't fit across. It has no tape either, as the
  window would be wider than the screen: the tape comes back on returning
  to Basic.

![Programmer mode in a 320-mode program](docs/programmer320.png)

Basic mode shows 9 significant digits and switches to scientific notation
beyond that; Scientific mode shows 16.

Arithmetic is SANE extended, with nothing altered afterwards: like Apple's
own Calculator, `0.3 + 0.6 - 0.9` shows 5.421010862427522e-20, the error of
holding those decimals in binary, and not 0.

![Basic mode with the paper tape](docs/tape.png)

### Keyboard

| Keys | Action |
| --- | --- |
| `0`–`9` `.` | digits (and `a`–`f` in Programmer hex) |
| `+` `-` `*` or `x` `/` `^` | operators (`^` is xʸ, Scientific) |
| `=`, Return, Enter | equals (enter, in RPN) |
| `(` `)` | parentheses (Scientific, Programmer) |
| `%` | percent (mod, in Programmer) |
| Delete | delete the last digit |
| Esc, or `c` outside Programmer | clear (C, then AC) |
| `n` | change sign |
| `p` `!` `e` | π, x!, EE (Scientific) |
| `&` `\|` `~` `<` `>` | AND, OR, one's complement, shift left, shift right (Programmer) |
| `h` `o` | HEX, OCT (Programmer) |
| ⌘1 ⌘2 ⌘3 | Basic, Scientific, Programmer |
| ⌘R ⌘T ⌘, | RPN, tape, thousands separators |
| ⌘C ⌘V | copy, paste |

## Requirements

- An Apple IIgs, or an emulator, with System 6. It has been developed and
  tested in [GSSquared](https://github.com/jawaidbazyar2/gssquared) with
  ROM 03 and System 6.0.1.
- About 105 KB of free memory while the window is open (an offscreen canvas
  for each mode, plus the label and display-font images), on top of the
  37 KB of code the Desk Manager loads at startup.
- The display uses Helvetica 20 when it is installed (a full System 6 install
  has it, from the SystemTools1 disk) and the Font Manager is running, as it
  is under the Finder. Otherwise it falls back to digits of its own. Many
  320-mode programs don't start the Font Manager.

## Installing

Download `Calc.0.5.1.shk` (a ShrinkIt archive) or `Calc.0.5.1.po`
(an 800K ProDOS disk image) from the
[releases page](https://github.com/emdeejay/gscalc/releases). Each holds
the desk accessory and a ReadMe, and nothing else. Copy `Calculator` into
`System/Desk.Accs` on your boot disk and restart; it then appears in the
Apple menu.

If you move the file by other means: it is file type `$B8` (NDA), aux type
`$0000`, and has a resource fork, so use a tool that keeps both forks.

## Building

You bring Apple's files; everything else installs with pip.

```sh
pip install gsasm a2til     # the toolchain, and the disk-image writer
python3 build.py --check    # what is needed, and what is still missing
python3 build.py            # build/Calculator (+ .rsrc), and build/calc.map
python3 build.py --disk     # ...plus build/calc.po, a bootable System 6.0.1
                            #    hard disk with the NDA in System/Desk.Accs
                            #    and a full install's fonts
python3 build.py --disk --no-fonts   # ...without them (tests the fallback)
python3 build.py --disk320  # ...plus build/calc320.po and calc320nofm.po,
                            #    with a 320-mode test program as System/Start
python3 build.py --release  # ...plus build/release/Calc.0.5.1.shk and
                            #    .po, the downloads: the NDA and a ReadMe
```

The build itself is entirely [gsasm](https://github.com/emdeejay/gsasm), a
clean-room MPW IIgs toolchain in Python: `build.py` only finds it, runs its
gsmake on `./makefile`, and writes `build/calc.map` (the labels' offsets,
for the test harness). A checkout is used if there is one (`$GSASM_PATH`,
`../gsasm` or `~/src/gsasm`), otherwise the installed package. Python 3.10
or later, and gsasm 0.7 or later (the first with gsmake).

Apple's own files are not in this repository, nor in gsasm or a2til. You
supply them:

- **The IIgs assembler interfaces and Rez types**, to build at all: the
  `AIIGSIncludes` folder of MPW IIGS or APW (`M16.Locator`, `M16.Memory`,
  `M16.QuickDraw`, `M16.Font`, `M16.Event`, `M16.Window`, `M16.Menu`,
  `M16.Desk`, `M16.Scrap`, `M16.MiscTool`, `M16.SANE`, `E16.SANE`) and
  `TypesIIGS.r` from its `RIIGSIncludes`. Set `$AIIGS_INCLUDES` to a folder
  holding `AIIGSIncludes/` and `TypesIIGS.r`. (A gsasm working tree that
  has them in `work/rincludes/` is found without it.)
- **System 6.0.1 disk images** (`.2mg`), for `--disk`: "Disk 2 of 7 System
  Disk" for the system, and "Disk 3 of 7 SystemTools1" and "Disk 5 of 7
  Fonts" for the fonts. Set `$SYS601_DISKS` to the folder holding them.
- **A ROM 03 image**, for the tests (see Testing).

`--disk` writes the image with [a2til](https://github.com/emdeejay/a2til)
(`$A2TIL_PATH`, `../a2til` or `~/src/a2til` for a checkout, otherwise the
installed package).

`src/layout.aii` (the keypads) and `src/glyphs.aii` (the fallback display
font) are generated: edit `tools/mklayout.py` or `tools/mkglyphs.py` and
re-run them. `tools/shots.py` retakes the screenshots in `docs/` from the
calculator running in the emulator.

## How it draws

The window is drawn into an offscreen canvas in fast RAM, and only the
rectangles that changed are copied to the screen, so nothing flickers and an
update event is a single copy. The canvas is kept in byte phase with the
window's position on screen, which makes the copy a straight byte copy and
keeps 640 mode's column-dependent dithered colours right. When nothing covers
the window, the copy writes screen memory directly with a block move per row
(the cursor hidden meanwhile); otherwise it goes through `PPToPort`, which
clips to whatever is in front.

Each mode has its own canvas. Switching modes resizes the window and copies
that mode's canvas, redrawing only what has changed since it was last shown.
After half a second with nothing happening, the calculator draws any mode it
hasn't drawn yet, so even the first switch into a mode is just a copy.

In 320 mode the layout doesn't change: keys, labels and the display are
still placed in 640-mode pixels, and their x is halved only where pixels are
written (the span filler, the label blitter, QuickDraw text, the screen
copy) and where the mouse is read. A 640-mode pixel is half as wide as a
320-mode one, so the window looks the same size in either mode. Labels and
text are drawn in 320 mode's own pixels, where Shaston is twice as wide, so
the mode bar is padded less and the tape is twice as wide. The keypads are
the exception: the bar and Programmer's labels need wider keys, so
`PixMode` swaps in 320-mode keypads (`BtnsBasic3`, `BtnsProg3`, generated
alongside the others). Helvetica needs no
widening there, and the fallback digits are halved.

Keys don't go through QuickDraw. Each rounded key is a few rows of masked byte
fills, and its label is copied from an atlas that QuickDraw draws each label
into once, the first time it is shown. A key is only redrawn when its label
changes; pressing or highlighting one just inverts it. A typed key is drawn
pressed in the same redraw as its result and released a few ticks later by a
run event, so nothing waits. The mode bar is laid out at open from its
labels' real widths. The Programmer bit field only redraws the digits whose
bit changed, and the tape only redraws when a line is added.

The display's small line and its big number are each redrawn only when their
text changes. The display font is drawn once at open, in Helvetica, then
widened 2× by a lookup table, because Mac fonts assume square pixels and a
640-mode pixel is about half as wide as it is tall. Each glyph sits
byte-aligned in that strip, so the number is drawn by the same blitter as the
key labels.

On a stock 2.8 MHz IIgs a digit key costs about 70,000–130,000 CPU cycles
(25–45 ms) from the key event to the screen, and `=` 150,000–230,000. A mode
switch is 650,000–1,100,000 cycles (about a quarter to a third of a second),
most of it the Window Manager resizing the window. `tests/bench_redraw.py`
measures these.

## Source layout

| File | Contents |
| --- | --- |
| `src/calc.aii` | NDA header and includes |
| `src/nda.aii` | Desk Manager entry points, memory, SANE start-up, window, events |
| `src/engine.aii` | Key actions, the algebraic and RPN evaluators, state |
| `src/math.aii` | Floating-point operators and functions (SANE) |
| `src/int64.aii` | 64-bit integer arithmetic for Programmer mode |
| `src/fmt.aii` | Number formatting, Copy/Paste, the tape |
| `src/draw.aii` | What to draw: keys, mode bar, display, bit field, tape; mouse and keyboard |
| `src/canvas.aii` | The offscreen canvas, key/label renderer, screen copy, Helvetica display font |
| `src/layout.aii` | Keypad tables: **generated** by `tools/mklayout.py` |
| `src/glyphs.aii` | Fallback display font and the pixel-doubling table: **generated** by `tools/mkglyphs.py` |
| `src/equates.aii` | Macros, constants and the direct-page layout |
| `src/calc.r` | Resources (RezIIgs) |
| `tests/host320/` | Host320, a minimal 320-mode desktop program to test 320 mode under |

## Testing

The tests boot the disks from `build.py --disk --disk320` in
[GSSquared](https://github.com/jawaidbazyar2/gssquared), open the
calculator from the Apple menu, and drive it as a user would: typed keys,
mouse clicks, the Mode menu, copy and paste. They read the display string,
the calculator's state and the screen out of emulated memory. The emulator
runs headless (no window), so they run as well over ssh on a box in a
cupboard as on your desk.

```sh
python3 build.py --disk --disk320
export GS2_BIN=/path/to/gssquared/build/GSSquared
python3 tests/all.py                  # every suite, several at once
python3 tests/test_calc.py [-k name]  # or one
python3 tools/box.py all              # ...on another machine (see tools/box.py)
```

| Suite | What it checks |
| --- | --- |
| `test_calc.py` | 134 cases over all three modes and RPN, and seven checks past the display string: digits really drawn, no false Rad or M, the tape redrawn after a mode switch, malformed clipboard text refused whole, Programmer's longest numbers drawn whole, the tape's lines, a wide window reopening on screen |
| `test_regress.py` | one case for every defect the December 2026 audit and its three reviews found |
| `test_320.py` | 320 mode, under Host320 (below), with and without the Font Manager |
| `test_math.py` | every function key against an independent 60-digit reference (`tests/ref.py`), at the value the calculator actually holds, over ordinary values, the edges of each domain and the ends of extended's range |
| `test_fuzz.py` | random calculations against the same reference: Basic chains, Scientific expressions with brackets and functions, Programmer integer chains in each base, RPN stack programs (all four levels checked) |
| `test_soak.py` | thousands of random keys, clicks and mode changes, checking what must hold whatever was pressed: every event handled, state in range, the number drawn whole, the same state always drawing the same pixels, the screen equal to a redraw from scratch, the code unchanged in memory |
| `bench_redraw.py` | CPU cycles per key and mode switch (not a pass/fail test) |

`tests/common.py` is what they share: a `Calc` that puts the calculator in
a known state before each case, asserts what the NDA did with each key and
click (taken, refused, or not its own), counts beeps, and checks the
invariants. `python3 tools/labels.py` names any label the sources use but
never define, which gsasm would otherwise assemble as 0.

Accuracy, as measured by `test_math.py`: results are the correctly rounded
16 digits of the true value except where SANE itself is not, chiefly eˣ
(and what is built on it) for large arguments, where the last digit can be
one out: e^700 is good to 16 digits, not 19.

Nothing on the System 6.0.1 disks runs in 320 mode, so `tests/test_320.py`
boots `build/calc320.po`, where Host320 (`tests/host320/`) replaces the
Finder as `System/Start`. It runs Basic and Programmer cases there, typed
and clicked, and checks the Mode menu (Scientific dimmed, ⌘2 refused, the
menu under its button), Programmer's keypad and its lack of a tape, the
tape in Basic, and what reopening keeps. Then it boots `calc320nofm.po`,
whose `NoFontMgr` file makes Host320 leave out the Font Manager, to test
the fallback digits, hex included. Host320's File menu also has Switch
Mode, which shuts the tools down and starts them again in the other screen
mode, as a program that offers both does: a third session switches to 640
mode and back with the calculator open, and checks that it is closed each
time, opens to fit the new screen, and keeps its value, memory and tape.

### The emulator

The tests talk to GSSquared over its debug protocol (`--debug`), using the
`gs2debug` Python client from the same checkout. That protocol can press
keys but can't yet move the mouse, so the tests need one addition,
`harness/gssquared-mouseevent.patch`: a `MOUSEEVENT` command that injects
mouse events the way `KEYEVENT` injects keys. It is proposed upstream as
[jawaidbazyar2/gssquared#262](https://github.com/jawaidbazyar2/gssquared/pull/262);
once that is merged, the patch step goes away.

```sh
git clone https://github.com/jawaidbazyar2/gssquared.git
cd gssquared
git submodule update --init
git -C vendored/SDL_ttf submodule update --init --depth 1
git apply /path/to/this/repo/harness/gssquared-mouseevent.patch
cmake -DGS2_PROGRAM_FILES=ON -DCMAKE_BUILD_TYPE=Release -S . -B build
cmake --build build --target GSSquared
cp "your ROM 03 image" build/resources/roms/apple2gs_rom3/main.rom
```

It builds on macOS and Linux (Debian 12 is what `tools/box.py setup`
builds on). `python3 build.py --check` says whether the binary, its
MOUSEEVENT client and the ROM are where the tests will look.

Set `GS2_WINDOW=1` to watch a run in a window; then keep the host mouse
off it, because a real mouse over the window moves the IIgs pointer too.
Each run uses a temporary machine config, so nothing is added to your
GSSquared configs. Open-Apple is the host key GSSquared's default gives it
(Command on a Mac, Alt elsewhere); `GS2_OPEN_APPLE=alt` or `=command` says
otherwise.

`GS2_SPEED=ludicrous` runs the emulated machine unthrottled (about ten
times a real IIgs), and every suite passes at either speed. With it, on a
16-core box, `tests/all.py` takes about 45 minutes, the fuzz and soak
seeds being the long ones; the rest are done in under ten. What bounds a
test's speed is less the emulator than the number of requests made to it:
GSSquared answers each at its next frame, 17 ms later, however small. So
the harness reads the NDA's memory in one piece where it wants many values
(`Emu.frozen`), and anything new should too.

`harness/` has the emulator client (`emu.py`), memory probes and
click-by-label and pop-up-menu helpers (`calc.py`), the disk builder
(`disk.py`), a persistent emulator daemon for experiments (`daemon.py`)
and a symbol-aware tracer (`trace.py`). Screenshots are drawn from super
hi-res memory. Bulk memory reads must go through `Emu.peek_ram`: it skips
the I/O page, because reading the IWM's motor switches there hangs the
ROM's disk code.

What an emulator can't show, and only hardware can: ADB key repeat and
timing, the display during real scanning, the beep, speed on an
unaccelerated machine, ROM 01, and memory that is really short or
fragmented.

## License

MIT; see [LICENSE](LICENSE). The build uses Apple's interface files (the
`M16.*` and `E16.SANE` macro and equate files, and `TypesIIGS.r`), and the
tests Apple's System 6.0.1 and a IIgs ROM. None of them is included here:
you supply your own (see Building).
