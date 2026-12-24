# Calculator — an Apple IIgs New Desk Accessory

A calculator desk accessory for GS/OS System 6 that works like the
present-day macOS Calculator: Basic, Scientific and Programmer modes, RPN,
a paper tape, and keyboard entry, with a Classic mode that copies Apple's
own Calculator. It is written in 65816 assembly and built
with the [gsasm](https://github.com/emdeejay/gsasm) toolchain (AsmIIgs,
LinkIIgs and RezIIgs, driven by an MPW makefile).

![Scientific mode](docs/scientific.png)

| Basic | Programmer | The Mode menu |
| --- | --- | --- |
| ![Basic mode](docs/basic.png) | ![Programmer mode](docs/programmer.png) | ![The Mode pop-up menu](docs/menu.png) |

## Features

- **Basic, Scientific and Programmer modes**, from the Mode pop-up menu or
  ⌘1 / ⌘2 / ⌘3. Switching modes keeps the current value.
- **Classic mode** (⌘4): Apple's own decimal Calculator, key for key.
  Its hexadecimal side is left out by design. See
  [Classic mode](#classic-mode) below.
- **Algebraic entry** with operator precedence, parentheses (implicit ×
  before and after a group, `(-` for a negative number or group, and open
  parentheses closed automatically at `=`), repeat-equals, operator
  replacement (`6 + × 2 =` is 12), macOS-style `%`, and an expression line
  above the result. Up to 23 operators and brackets can be pending; one
  more is refused with a beep.
- **RPN** (the RPN button, the Mode menu's RPN item, or ⌘R) with an X/Y/Z/T stack; the `=`, `(` and `)`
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
  the Mode menu: the menu's RPN item and ⌘R switch RPN on and off. Programmer uses `Byt` and
  `Wrd` for the labels that still don't fit (and RPN's keys read `ent`, `swp` and `rdn`), and has no bit field, since 64 bits don't fit across. It has no tape either, as the
  window would be wider than the screen: the tape comes back on returning
  to Basic.

![Programmer mode in a 320-mode program](docs/programmer320.png)

Basic mode shows 9 significant digits and switches to scientific notation
beyond that; Scientific mode shows 16.

Arithmetic is SANE extended, with nothing altered afterwards: like Apple's
own Calculator, `0.3 + 0.6 - 0.9` shows 5.421010862427522e-20, the error of
holding those decimals in binary, and not 0.

![Basic mode with the paper tape](docs/tape.png)

### Classic mode

Classic mode (Classic in the Mode menu, or ⌘4) is a copy of the decimal
calculator in Apple's own Calculator desk accessory, the one that comes
with System 6: its window, its keys, its display, and its arithmetic key
for key. It is there for anyone who wants the calculator they already
know.

![Classic mode](docs/classic.png)

Classic is decimal only, by design. Apple's Calculator also has a
hexadecimal side, and Classic does not copy it; for hexadecimal, use
Programmer mode (⌘3).

- Each operator is carried out as it is typed, with no precedence:
  `2 + 3 * 4 =` is 20.
- `=` again repeats the last operation. `2 + =` is 4, `8 / =` is 0.125
  (the reciprocal), and `-` first of all subtracts from 0.
- Ten significant digits, with no separators, written as Apple's writes
  them: `5.`, `.5`, `1.000000000e+10`. A number is shown as typed, up to
  19 characters.
- Nothing is an error. Dividing by zero gives `Infinity`, 0 ÷ 0 gives `Not
  a number`, and both are values the next operation carries on from.
- The keys are Apple's: digits, `.`, `+` `-` `*` `/`, `=` or Return, and
  Esc for Clr. Every other key does nothing, as it does in Apple's:
  no `%`, no `n`, no Delete, no Copy or Paste, no tape, no RPN. (One
  oddity of Apple's is kept: `=` straight after such a key takes the
  number on the display as if it had just been typed, so it neither
  repeats the last operation nor gives a reciprocal.)
- A `.` with no digit is `Not a number`, as in Apple's.

**To leave Classic**, press ⌘1, ⌘2 or ⌘3, or click the small arrow in the
window's bottom left corner, which opens the Mode menu. The number shown
goes with you; Infinity and Not a number become 0. Coming in, the number
shown comes too. Tape, RPN and separator settings are left as they were
for the other modes; the Mode menu's RPN item is dimmed while in Classic.

Classic differs from Apple's Calculator in what it leaves out. Apple's
window has a zoom box that opens its hexadecimal side (Dec and Hex
buttons, keys A to F, and the `h` key to switch): Classic has no zoom
box, and `h` does nothing there. Apple's has an About mark in the corner
where Classic has its arrow. Classic is offered in 640 mode only: in a 320-mode program it is dimmed in the Mode menu, ⌘4
beeps, and a calculator last closed in Classic opens in Basic.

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
| ⌘1 ⌘2 ⌘3 ⌘4 | Basic, Scientific, Programmer, Classic |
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

Download `Calc.0.6.0.shk` (a ShrinkIt archive) or `Calc.0.6.0.po`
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
python3 build.py --release  # ...plus build/release/Calc.0.6.0.shk and
                            #    .po, the downloads: the NDA and a ReadMe
python3 build.py --console  # ...plus build/CalcTest and calctest.po: the
                            #    engine with no window, for batch tests
                            #    (pip install -r requirements-test.txt first)
```

### Getting Python

Any Python 3.10 or later will do. If you have none, or an older one, the
quickest way to get one is [uv](https://docs.astral.sh/uv/), which
installs Python for you and keeps it out of the system's way:

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh   # or: brew install uv, or: pipx install uv
uv python install 3.12      # a Python of uv's own
uv venv --python 3.12       # ./.venv, using it
source .venv/bin/activate   # python3 and pip now mean that one
uv pip install gsasm a2til
```

Which Macs uv runs on, from its
[platform policy](https://docs.astral.sh/uv/reference/policies/platforms/)
(dated 20 March 2026): Intel and Apple Silicon Macs are both Tier 1, and
"uv supports macOS 13+ (Ventura)". It is known to work on macOS 12 if a
`realpath` executable is installed. macOS 13 and later have one in
`/bin`; macOS 12 does not, and `brew install coreutils` installs it only
under the name `grealpath`, so also put
`$(brew --prefix coreutils)/libexec/gnubin` on your `PATH` to have a plain
`realpath`. Anything older than macOS 12 is not supported by uv.

On an older Mac, use the installer from
[python.org](https://www.python.org/downloads/macos/) (3.10 or later; it
supports older macOS releases than uv does) and plain pip:
`python3 -m pip install gsasm a2til`.

### The toolchain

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
| `src/classic.aii` | Classic mode: Apple's Calculator's arithmetic, keys and number format |
| `src/math.aii` | Floating-point operators and functions (SANE) |
| `src/int64.aii` | 64-bit integer arithmetic for Programmer mode |
| `src/fmt.aii` | Number formatting, Copy/Paste, the tape |
| `src/draw.aii` | What to draw: keys, mode bar, display, bit field, tape; mouse and keyboard |
| `src/keymap.aii` | Which key does what: characters to action codes, by mode |
| `src/fit.aii` | The display number's width, and fitting it: as many digits as there is room for |
| `src/canvas.aii` | The offscreen canvas, key/label renderer, screen copy, Helvetica display font |
| `src/layout.aii` | Keypad tables: **generated** by `tools/mklayout.py` |
| `src/glyphs.aii` | Fallback display font and the pixel-doubling table: **generated** by `tools/mkglyphs.py` |
| `src/equates.aii` | Macros, constants and the direct-page layout |
| `src/calc.r` | Resources (RezIIgs) |
| `tests/host320/` | Host320, a minimal 320-mode desktop program to test 320 mode under |
| `test/calctest.aii`, `stubs.aii` | CalcTest, the console test target: the engine files under [gstest](https://github.com/emdeejay/gstest)'s guest test runner |
| `harness/calc.py` | The Calculator's side of the window tests: its disks, where it is in the Apple menu, its label map, and its state and keypad read from memory |
| `harness/calctest.py` | The Calculator's side of the console target: scripts to key vectors, and the state read back |
| `harness/gstestdep.py` | Which gstest the tests need, and what to say when another is found |
| `requirements-test.txt` | The gstest the tests use, pinned, with gsasm and a2til |

## Testing

The tests boot the disks from `build.py --disk --disk320` in
[GSSquared](https://github.com/jawaidbazyar2/gssquared), open the
calculator from the Apple menu, and drive it as a user would: typed keys,
mouse clicks, the Mode menu, copy and paste. They read the display string,
the calculator's state and the screen out of emulated memory. The emulator
runs headless (no window), so they run as well over ssh on a box in a
cupboard as on your desk.

```sh
pip install -r requirements-test.txt  # gstest, which drives the emulator: the window's tests and the console tests (below)
python3 build.py --disk --disk320
python3 build.py --console            # CalcTest and its disk: test_math, test_fuzz
out=$(gstest emulator build) && eval "$out"  # GSSquared's release 1.2.0, the one gstest supports; sets GS2_BIN
python3 tests/all.py                  # every suite, several at once
python3 tests/test_calc.py [-k name]  # or one
python3 tools/box.py all              # ...on another machine: every suite of tests/all.py; math and fuzz need more there (below)
```

`tools/box.py` was written before the tests used gstest and has not
been brought up to it: `setup` builds GSSquared on the other machine
but installs no gstest there, and the suites are run with that
machine's bare `python3`. On a machine with no gstest they stop at
once, saying so. Until that is done (a follow-up), install
`requirements-test.txt` into that `python3` yourself.

| Suite | What it checks |
| --- | --- |
| `test_calc.py` | 153 cases over all four modes and RPN, and ten checks past the display string: digits really drawn, no false Rad or M, the tape redrawn after a mode switch, malformed clipboard text refused whole, Programmer's longest numbers drawn whole, the tape's lines, a wide window reopening on screen, two mode switches (the mode, the number, and every pixel of the window against what that mode draws from nothing; one arranged to be likely to draw its canvas then and one to find it drawn ahead, with which it was seen to be in the log, not in the verdict), Classic's window (Apple's size and keys, no tape, other modes' settings untouched), Classic kept across closing |
| `test_regress.py` | one case for every defect the December 2026 audit and its three reviews found |
| `test_320.py` | 320 mode, under Host320 (below), with and without the Font Manager |
| `test_review.py` | one case for each finding of the 14 December 2026 hands-on review and of the review of its repairs, in both screen modes; what the tape, RPN's keys and the Mode menu's check marks look like is checked on the screen; a defect not yet repaired would be listed in it as open and not fail the run (none is) |
| `test_math.py` | every function key against an independent 60-digit reference (`tests/ref.py`), at the value the calculator actually holds, over ordinary values, the edges of each domain and the ends of extended's range. On the console target (below) |
| `test_fuzz.py` | random calculations against the same reference: Basic chains, Scientific expressions with brackets and functions, Programmer integer chains in each base, RPN stack programs (all four levels checked), Classic mode's key sequences (the display after every key, against a model of Apple's Calculator). On the console target (below) |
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

### The console target

Typing into a window costs a frame or more a key. `build.py --console`
builds a second program from the same engine source files, `CalcTest`,
with no window at all: the engine, arithmetic, formatting, key map
(`keymap.aii`) and display fitting (`fit.aii`) of the NDA, plus stubs for
the window code. It boots as `System/Start` on a cut-down System 6.0.1
disk (GS/OS and its tool patches, no Finder), starts SANE, and waits for
the host under a small guest test runner. The host loads a batch of key
vectors into its memory, lets it run until it says it is done, and reads
every result while the machine is stopped.

The runner, its host side and the disk builder are
[gstest](https://github.com/emdeejay/gstest), a test tool for GS/OS
programs that began here and is now a package of its own. This repository
has only the Calculator's part: `test/calctest.aii`, the program, and
`harness/calctest.py`, which turns scripts into key vectors.
`requirements-test.txt` pins the gstest to use: a release on PyPI,
exactly (`gstest[guest,images]==0.3.0`). That one line is everything the tests,
window and console, need beyond the build: it brings gsasm and a2til with it (gstest's `guest`
and `images` extras), so it does no harm to have installed them already
for the build and none to have skipped that.

```sh
pip install -r requirements-test.txt  # gstest (uv pip install -r ..., with uv)
python3 build.py --console
python3 tests/test_console.py         # its own tests, and 4000 basic fuzz cases
python3 tests/test_fuzz.py --n 4000 --shards 4   # all five generators, on four machines
python3 tests/test_math.py            # the function grid
python3 tests/fidelity.py             # the basic cases through the window too
python3 tests/fidelity.py -k rpn      # ...or a generator's, step by step (basic, sci, prog, rpn, classic)
python3 tests/test_depend.py          # the dependency itself; needs no emulator
python3 tests/test_harness.py         # the harness's own logic, on a fake machine; no emulator
python3 tests/test_console.py -k classic   # Classic mode against its model
python3 tests/fidelity.py --classic        # ...and through the window
```

When the pin moves (after a `git pull`, say), the gstest already installed
has to be replaced, and a plain `pip install -r` can leave it where it is.
Either of these replaces it:

```sh
pip install --force-reinstall -r requirements-test.txt
uv pip install --reinstall-package gstest -r requirements-test.txt
```

Both leave gsasm and a2til installed as well, whether or not they were
there before. (pip's `--no-deps` would not: it replaces gstest alone.)

You don't have to remember to: `build.py --console` and every test that
boots the emulator check which gstest they have found (`harness/gstestdep.py`): its contract
and revision, and then, by name, what the tests call of it, since two
commits of gstest with the same version and revision have differed in
that before it had releases (`gstest.batch.RunnerHang` is what tells the batch API used here from
the ones before it, `run_cases` must take each keyword the
harness gives it, as a keyword, and `gstest.desktop` must have what the
window's tests drive the machine with). The revision asked for is 11,
gstest 0.3.0's: the release candidate pinned before it is 8 (the first
gstest with both the desktop driver and the unit layer), and one that
has only either is 7 or less. If it is
an earlier one, or something else that happens to be called `gstest`,
they stop and say so, with the command above, before they look for
anything else. "Earlier" goes by gstest's revision number: the pinned
release is the one that made it revision 11, so an install of anything
before the pin is caught. (A later pin that needs something new of
gstest has to come with a new revision there, and the number in
`gstestdep.py` raised to it.) `python3 build.py --check` shows the same on its `gstest`
line.

`test_console.py` runs the tests assembled into CalcTest and then
`test_fuzz.py`'s Basic generator with the same seeds and the same
acceptance rules. `fidelity.py` types the same cases into the NDA's window
and checks that the display and the expression line come out the same
from both.

`test_fuzz.py` and `test_math.py` test the calculator's arithmetic, not
its window, and run on the console target alone: the engine in CalcTest
is the NDA's whole engine (Scientific, Programmer and RPN with it; four
of its assembled tests are there to say so). A generator's run is one
table of cases for gstest's batch API, each case the keys of a program
with a look at the calculator after every step, 32 cases to a batch;
`--shards N` deals the batches out to N emulators, and the results are
the same whatever N is (`--digest` prints a hash of everything every
case showed, to compare: its displays, the beeps of each step, and the
tape lines the case itself wrote and how many, not what an earlier case
left on the tape). The lines are counted key by key, by how far the
tape's head moved round its 24 slots, and a head that has not moved is
told from one that went all the way round by the slot it stands at; so
a case that rewrites the whole tape with the lines already on it has
24, and one that writes 48 has 48. One thing is not seen, and no key of
the calculator does it: a single key that adds exactly 24 lines (or 48)
of which the first is, byte for byte, the line it overwrites is counted
as adding none, and a single key that adds 48 different lines as 24
(`test/calctest.aii`, `CVTapeAfter`; the assembled test
`vector.tape-lines-of-one-key` holds it to 0, 2, 23 and 24). What a case did is counted in the machine from the
case's own first key, so neither it nor the size of its output depends
on the cases before it (`test_fuzz.py --shardtest` runs a case that
stands near the output limit on one machine and on two).

Every key a case types must be taken. CalcTest counts the keys typed
and keeps the ones the calculator's key map declines, and a case fails
unless those are the keys it said would be dead, key for key and step
for step ("the calculator's key map declined 1 of the keys typed ('4'),
and the case says it declines 0"): a digit that stopped mapping cannot
pass by leaving the cleared register to be worked on, and one key that
stopped cannot hide behind another that started. An error later in a
step excuses nothing; one that ends a step early excuses only the keys
it kept from being typed. CalcTest keeps the first 16 declined keys of
a case; a case in which more are declined fails for that alone ("...the
case cannot be checked key for key"), since the 17th could be any key.
No generator makes one. The one key that is dead on purpose is `e` in Basic,
which has no EE; the Basic generator says so on the step that types it
(`Step(..., dead="e")`), and `fidelity.py` types it into the window as a
key the NDA must leave to the system. `--junit-xml FILE` writes them for a CI
system. What they no longer do is move the mouse. Three things only the window
can show stay with the window's tests: that a click on a button reaches
its action, that the second layer is chosen by `fn`, and that the window
stays within its bounds. `fidelity.py -k` keeps them for these very
cases: it runs a generator's own cases down both roads, the window key
by key and click by click (`{name}` and `{fn:name}` are real clicks, each
asserted to have been dispatched, and the window's invariants, bounds
included, are checked at the end of every case), and compares every
step: the results must be there for every case from both roads, step for
step, with the same beeps from the first step on. `test_calc.py`,
`test_regress.py` and the other window suites are that tier's own tests.

`tools/box.py` has not been brought to the gstest-based suites. `box.py
all` runs `tests/all.py` on the other machine, and that selects
`test_math.py` and `test_fuzz.py` (seeds 1 to 3) along with the window's
suites; but `box.py setup` neither installs gstest there nor builds or
copies the console target, so on a fresh machine those four fail for
want of them and the window's suites run. (`test_console.py` and
`fidelity.py` are not in `tests/all.py`, and `box.py all` does not run
them at all.) Run the gstest-based suites where gstest is installed and
`build.py --console` has been run (the commands above); bringing
`box.py` to them is a follow-up, not part of this work. The console target does not use the mouse, so any
GSSquared gstest supports will do. gstest finds the emulator through `GS2_BIN`, as the other
tests do. It uses the ROM 03 image in its own assets directory
(`$GSTEST_ASSETS`, by default `~/.config/gstest/assets`; see gstest's
README) if there is one, and otherwise the one the emulator was given
(below). When it is given a ROM, gstest reads the ROM back out of the
running machine and refuses to go on unless it is that one, byte for
byte: the tests do not pass on a ROM other than the one named. (The
emulator can only be handed a ROM in a roundabout way, which differs by
platform; on Linux that way has not been run yet, and the check is what
stands behind it.) `build.py --console` builds the disk from the same System 6.0.1
"System Disk" image as `--disk` (`$SYS601_DISKS`).

Classic mode is tested against Apple's Calculator itself.
`tests/classic_ref.py` is a model of Apple's in exact arithmetic, and
`tests/classic_apple.json` holds key sequences with the display Apple's
showed after each key; `test_console.py -k classic` checks Classic
against both, the display after every key of 4,000 random sequences
included. With Apple's Calculator to hand (it is on the System 6.0.1
disks, and is not in this repository), `tools/applecalc_cases.py` and
`tools/applecalc_random.py` type the same keys into Apple's window and
into Classic and require the same text from both.

### The emulator

Nothing in this repository talks to the emulator: gstest does, over
GSSquared's debug protocol (`--debug`). The window tests use gstest's
desktop driver (`gstest.desktop`), which types, clicks, pulls down menus
and reads the screen for any GS/OS desktop program; this repository adds
what is the Calculator's (`harness/calc.py`).

The window tests move and click the mouse with GSSquared's `MOUSEEVENT`
debug command, which is upstream (pull request
[#262](https://github.com/jawaidbazyar2/gssquared/pull/262), merged
2026-12-16) and in GSSquared's releases from 1.2.0; an older GSSquared
lacks it, and gstest says so before it boots anything. The GSSquared
gstest 0.3.0 supports is that release, 1.2.0 (upstream's tag `v1.2.0`,
commit `c4f451bb`). `gstest emulator build` (the Testing commands above)
builds it, as it is upstream, in `~/.cache/gstest/gssquared-1.2.0`, and
`eval "$(gstest emulator path)"` finds it again in a new shell. By
hand, the same:

```sh
git clone https://github.com/jawaidbazyar2/gssquared.git
cd gssquared
git checkout c4f451bb87d8243b7aa9338122f45647370916ee   # the release 1.2.0
git submodule update --init
git -C vendored/SDL_ttf submodule update --init --depth 1
cmake -DGS2_PROGRAM_FILES=ON -DCMAKE_BUILD_TYPE=Release -S . -B build
cmake --build build --target GSSquared
cp "your ROM 03 image" build/resources/roms/apple2gs_rom3/main.rom
export GS2_BIN=$PWD/build/GSSquared
```

`GS2_BIN` is how gstest finds the emulator; there is no default path
(`gstest emulator build` and `path` print the line that sets it). The
Python client is taken from the same checkout (`GS2_ROOT`, if it is
somewhere else), and a client too old for the tests is refused by name of
what it lacks. Keep the checkout somewhere that lasts: not a temporary
folder.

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
(`emu.memory.frozen`, gstest's), and anything new should too.

`harness/` has the Calculator's memory probes and its click-by-label and
pop-up-menu helpers (`calc.py`), the disk builder (`disk.py`), and a
persistent emulator daemon for experiments (`daemon.py`, a dozen lines
over `gstest.daemon`). The `emu` the tests pass around is a
`gstest.desktop.Desktop`; gstest's README, "The desktop driver", says what
it can do, and `gstest.trace` is the symbol-aware tracer that used to be
here. Screenshots are drawn from super hi-res memory. Bulk memory reads
must go through `emu.memory.read_ram`: it skips the I/O page, because
reading the IWM's motor switches there hangs the ROM's disk code.

What an emulator can't show, and only hardware can: ADB key repeat and
timing, the display during real scanning, the beep, speed on an
unaccelerated machine, ROM 01, and memory that is really short or
fragmented.

## License

MIT; see [LICENSE](LICENSE). The build uses Apple's interface files (the
`M16.*` and `E16.SANE` macro and equate files, and `TypesIIGS.r`), and the
tests Apple's System 6.0.1 and a IIgs ROM. None of them is included here:
you supply your own (see Building).
