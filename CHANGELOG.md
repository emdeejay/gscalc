# Changelog

## 0.6.0

- Classic mode (Mode menu, or ⌘4): the decimal calculator of Apple's
  Calculator desk accessory, key for key. Immediate execution with no precedence, Apple's `=` (repeat,
  `2 + =`, `8 / =` as the reciprocal), ten significant digits written as
  Apple's writes them, Infinity and Not a number as values, and Apple's
  window and keys. Keys Apple's hasn't do nothing there. The arrow in the
  window's bottom left corner, or ⌘1 / ⌘2 / ⌘3, leads back out. Classic
  copies Apple's decimal calculator only: Apple's hexadecimal side (the
  zoom box, Dec and Hex, keys A to F, the `h` key) is left out by design,
  and Programmer mode is the place for hexadecimal. Classic is offered in
  640 mode only. Basic mode is unchanged. In the Mode menu Classic is the
  fourth mode, above the line; the RPN item below it is dimmed while in
  Classic, which has no RPN.

Repairs from a tester's hands-on review of 0.5 (`tests/test_review.py`
has a case for each).

- Scientific: a sum too long for the expression line no longer draws
  over the Rad and M indicators.
- A closed group stays on the expression line: after `5+(6x2)` the line
  reads `5+(6x2)`, not `5+`. The same goes for a function's or a
  constant's text before its operator is pressed.
- Tape: a line too wide for the paper is shortened from its start, with
  `...`, and no longer runs into the paper's edge. A result too wide
  gives up its `= ` before any digit.
- The expression line and the tape write what the keys show: π (was
  `pi`), `10%` (was `pct(10)`), `8«2` and `8»2` (were `8<<2`, `8>>2`).
- RPN is in the Mode menu, checked when on. In 320 mode, where the mode
  bar has no RPN key, this is the way to leave RPN with the mouse.
- 320 mode: RPN's keys read `ent`, `swp` and `rdn`; `enter`, `x<>y` and
  `roll` did not fit them.
- `%` after an operand whose text fills the expression line's buffer (a
  closed group of some 80 terms) is no longer left off the line and the
  tape: the operand's oldest text makes way for it.
- `%` after `=` starts a new line: `10 = %` reads `10%`, not `10 =`
  over a display of 0.1.

Testing: the tests run on gstest 0.3.0, from PyPI
(`gstest[guest,images]==0.3.0` in `requirements-test.txt`), in GSSquared's
release 1.2.0, which `gstest emulator build` builds. The console target
(CalcTest) and the window tests both go through gstest. Classic has a
generator in `tests/test_fuzz.py` (`-k classic`: the display after every
key against the model of Apple's Calculator), and `tests/fidelity.py -k
classic` runs it through the window too.
`tests/test_depend.py` and `tests/test_harness.py` need no emulator.
`tools/check_public.py` checks a tree before it is published.

## 0.5.1

- Programmer: the shift-by-y keys read x«y and x»y in 640 mode, as they
  already did in 320 mode.
- Programmer: the base in use (HEX, DEC or OCT) is now the white key and
  the other two are plain text, so white means "on" as it does for RPN,
  Tape and 1,000.
- Programmer: a narrower space between groups of hex digits.

## 0.5.0

The first release.

- Basic, Scientific and Programmer modes, in 640 mode; Basic and
  Programmer in 320 mode.
- Algebraic entry with precedence and parentheses, or RPN with a
  four-level stack.
- SANE extended arithmetic, shown to 9 digits in Basic and 16 in
  Scientific; 64-bit integers in hex, decimal and octal in Programmer.
- Paper tape, memory keys, thousands separators, copy and paste, and
  keyboard entry throughout.
