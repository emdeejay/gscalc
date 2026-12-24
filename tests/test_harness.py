#!/usr/bin/env python3
"""harness/calc.py's Buttons against a calculator written for the test:
no emulator.  What went wrong in the move to gstest.desktop, each as a
case that failed before.

    python3 tests/test_harness.py
"""
import contextlib
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import calc                                   # noqa: E402
from gstest.desktop import MenuRecord                      # noqa: E402

BASE = 0x040000
A = dict(PREBUSY=0x100, MODE=0x102, CANVALM=0x104, IS320=0x10A, WINPTR=0x10C, CURBTNS=0x110,
         MODEMENUH=0x112)
END = 0x2000
WIN = 0x050000                    # the window record; its boundsRect is at +8
TABLES = {0: 0x400, 1: 0x600, 2: 0x800}     # each mode's keypad, in the NDA's bank
ROW = 15                          # an item of the Mode menu, in pixels
MODE_AT = {0: (30, 10), 1: (30, 110), 2: (30, 210)}     # the Mode button's (top, left) per mode
DISP = 0x300                      # the display's text, in the NDA; EvDone is 10 before it


class Syms:
    base = BASE
    offs = [0, END]
    by = {n: BASE + o for n, o in A.items()}

    def addr(self, name):
        return self.by[name.upper()]


class Clock:
    """time.monotonic for the harness: a second passes at every wait."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class Machine:
    """A gstest Desktop, as far as Buttons uses one, on a calculator
    that draws other modes' canvases ahead: while it does (`busy` looks
    to come), Mode and the keypad in memory are the mode being drawn."""

    def __init__(self, mode=0, busy=0, drawing=2, menu=None):
        self.true_mode, self.busy, self.drawing = mode, busy, drawing
        self.menu = menu if menu is not None else MenuRecord(id=1, width=90, height=6 * ROW,
                                                             items=6)
        self.valid = [0, 0, 0]            # no canvas is ever drawn ahead to the end
        self.done = 7                     # EvDone
        self.unsized_looks = 0            # how many looks the menu record is not yet sized for
        self.is320 = False
        self.log = []
        self.snapshots = 0
        self.clock = Clock()
        self.memory, self.mouse = self, self
        self._frozen = None
        self.ram = bytearray(0x10000)
        for m, at in TABLES.items():      # one button per mode: "Mode", somewhere different
            top, left = MODE_AT[m]
            label = at + 0x100
            self.ram[label:label + 5] = b"Mode\0"
            self.ram[at:at + 18] = struct.pack("<9H", top, left, top + 12, left + 60, 1, 0, 0,
                                               label, label + 4)
            self.ram[at + 18:at + 20] = b"\xff\xff"

    # -- the NDA's memory, as it would be read now ---------------------------
    def _image(self):
        busy = self.busy > 0
        if busy:
            self.busy -= 1
        mode = self.drawing if busy else self.true_mode
        img = bytearray(self.ram)
        struct.pack_into("<H", img, A["PREBUSY"], int(busy))
        struct.pack_into("<H", img, A["MODE"], mode)
        struct.pack_into("<3H", img, A["CANVALM"], *self.valid)
        struct.pack_into("<H", img, A["IS320"], 0x8000 if self.is320 else 0)
        struct.pack_into("<I", img, A["WINPTR"], WIN)
        struct.pack_into("<H", img, A["CURBTNS"], TABLES[mode])
        struct.pack_into("<I", img, A["MODEMENUH"], 0x060000)
        # the display's text is shared: while another mode is drawn it is that mode's
        text = b"0000 0000 0000 0055\0" if busy else b"0.3333333333\0"
        img[DISP:DISP + len(text)] = text
        struct.pack_into("<H", img, DISP - 10, self.done)
        return bytes(img)

    @contextlib.contextmanager
    def frozen(self, addr, n):
        if self._frozen is not None:
            yield
            return
        self.snapshots += 1
        self._frozen = self._image()
        try:
            yield
        finally:
            self._frozen = None

    def read(self, addr, n):
        if addr >> 16 == WIN >> 16:
            return struct.pack("<hh", -28, -8) if addr == WIN + 8 else bytes(n)
        img = self._frozen if self._frozen is not None else self._image()
        return img[addr - BASE:addr - BASE + n]

    def word(self, addr):
        return int.from_bytes(self.read(addr, 2), "little")

    def long(self, addr):
        return int.from_bytes(self.read(addr, 4), "little")

    # -- the driver ---------------------------------------------------------
    def wait(self, seconds):
        self.clock.t += 1.0

    def click(self, x, y, **how):
        self.log.append(("click", x, y))

    def popup(self, at):
        return Popup(self, at)

    def menu_record(self, handle):
        if self.unsized_looks > 0:
            self.unsized_looks -= 1
            return MenuRecord(id=1, width=0, height=0, items=6)
        return self.menu


class Popup:
    def __init__(self, machine, at):
        self.m, self.at, self.is_open = machine, at, False

    def open(self, before=0.2):
        self.m.rested = before
        self.m.log.append(("press", *self.at))
        self.is_open = True
        return self

    def move_by(self, dy, dx=16):
        self.m.log.append(("drag", dy))
        return self

    def release(self):
        self.m.log.append(("release",))
        self.is_open = False

    def cancel(self, error=None):
        if self.is_open:
            self.m.log.append(("cancel",))
            self.is_open = False


def buttons(machine):
    return calc.Buttons(machine, Syms(), None)


def at(mode):
    """Where the Mode button's middle is on the screen, in `mode`."""
    top, left = MODE_AT[mode]
    return 8 + left + 30, 28 + top + 6


class TheModeMenu(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(calc.time, "monotonic", lambda: self.m.clock())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_drag_is_from_the_mode_shown_not_the_one_being_drawn(self):
        self.m = Machine(mode=0, busy=3, drawing=2)
        buttons(self.m).pick("Mode", "Scientific")
        self.assertEqual(self.m.log, [("press", *at(0)), ("drag", ROW), ("release",)])

    def test_it_does_not_wait_for_the_other_canvases_to_be_drawn(self):
        # A test of the redraw done when a mode is first shown has to be able to
        # get there before the calculator has drawn that mode's canvas ahead.
        self.m = Machine(mode=0, busy=0)          # idle, and nothing drawn ahead yet
        buttons(self.m).pick("Mode", "Programmer")
        self.assertEqual(self.m.clock.t, 0.0, "it waited, with the calculator not busy")
        self.assertEqual(self.m.snapshots, 1)
        self.assertEqual(self.m.log, [("press", *at(0)), ("drag", 2 * ROW), ("release",)])

    def test_mode_and_the_keypad_come_from_one_reading_taken_while_not_busy(self):
        self.m = Machine(mode=1, busy=0)
        b = buttons(self.m)
        real = self.m._image

        readings = []

        def image():
            if readings:                          # every reading after the first is mid-draw
                self.m.busy = 1
            readings.append(1)
            return real()
        self.m._image = image
        b.pick("Mode", "Basic")
        self.assertEqual(self.m.log, [("press", *at(1)), ("drag", -ROW), ("release",)])

    def test_a_calculator_that_never_stops_drawing_is_reported_and_nothing_pressed(self):
        self.m = Machine(mode=0, busy=10 ** 9)
        with self.assertRaises(calc.StillDrawing):
            buttons(self.m).pick("Mode", "Scientific")
        self.assertEqual(self.m.log, [])
        self.assertLessEqual(self.m.clock.t, 61)

    def test_a_menu_record_with_no_items_is_refused_and_the_button_let_go(self):
        # (320 mode's "Scientific is refused" case: with an unsized record the drag
        # was by 0 pixels, the click still counted, and the case passed untried)
        self.m = Machine(mode=2, menu=MenuRecord(id=1, width=0, height=0, items=0))
        with self.assertRaisesRegex(AssertionError, "Mode menu"):
            buttons(self.m).pick("Mode", "Scientific")
        self.assertEqual(self.m.log, [("press", *at(2)), ("cancel",)])

    def test_a_menu_with_the_wrong_number_of_items_is_refused_too(self):
        self.m = Machine(mode=0, menu=MenuRecord(id=1, width=90, height=3 * ROW, items=3))
        with self.assertRaisesRegex(AssertionError, "Mode menu"):
            buttons(self.m).pick("Mode", "RPN")
        self.assertEqual(self.m.log, [("press", *at(0)), ("cancel",)])

    def test_a_menu_not_yet_sized_is_refused(self):
        self.m = Machine(mode=0, menu=MenuRecord(id=1, width=0, height=0, items=6))
        with self.assertRaisesRegex(AssertionError, "Mode menu"):
            buttons(self.m).pick("Mode", "RPN")
        self.assertEqual(self.m.log, [("press", *at(0)), ("cancel",)])


class AClick(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(calc.time, "monotonic", lambda: self.m.clock())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_button_is_looked_up_in_the_keypad_shown(self):
        self.m = Machine(mode=0, busy=2, drawing=1)
        buttons(self.m).click("Mode")
        self.assertEqual(self.m.log, [("click", *at(0))])

    def test_it_does_not_wait_for_canvases_either(self):
        self.m = Machine(mode=0)
        buttons(self.m).click("Mode")
        self.assertEqual(self.m.clock.t, 0.0)

    def test_never_steady_is_reported(self):
        self.m = Machine(mode=0, busy=10 ** 9)
        with self.assertRaises(calc.StillDrawing):
            buttons(self.m).click("Mode")
        self.assertEqual(self.m.log, [])


class AnEventNeverHandled(unittest.TestCase):
    """The timeout says how far the machine ran meanwhile: a host that
    gave the emulator no time and a calculator that took no notice are
    different findings."""

    def probe(self, cycles_per_wait):
        m = Machine()
        m.cycle = 1000
        m.backend = mock.Mock(cycles=lambda: m.cycle,
                              registers=lambda: {"pc": 0x05C6AF})
        m.position = lambda: (123, 45)
        wait = m.wait

        def waited(seconds):
            wait(seconds)
            m.cycle += cycles_per_wait
        m.wait = waited
        p = calc.CalcProbe.__new__(calc.CalcProbe)
        p.emu, p.addr = m, {"disp": BASE + 0x300}
        self.m = m
        return p

    def test_the_message(self):
        p = self.probe(cycles_per_wait=2_000_000)
        with mock.patch.object(calc.time, "monotonic", lambda: self.m.clock()):
            with self.assertRaises(TimeoutError) as e:
                p.wait_done(p.done, timeout=20)
        text = str(e.exception)
        self.assertTrue(text.startswith("calculator never handled the event"))
        self.assertIn("the machine ran 2,000,000 cycles in the next 0.5 s", text)
        self.assertIn("pointer at (123, 45)", text)
        self.assertIn("pc 05C6AF", text)

    def test_a_machine_that_did_not_run_is_told_apart(self):
        p = self.probe(cycles_per_wait=0)
        with mock.patch.object(calc.time, "monotonic", lambda: self.m.clock()):
            with self.assertRaises(TimeoutError) as e:
                p.wait_done(p.done, timeout=20)
        self.assertIn("the machine ran 0 cycles", str(e.exception))


class ADiagnosisCostsNothing(unittest.TestCase):
    """The cycle count was read before every wait, for a
    message that is only wanted if the wait fails; a read that went
    unanswered cost the connection, and failed a click that had worked."""

    def test_an_event_already_handled_asks_the_machine_nothing_more(self):
        m = Machine()
        asked = []

        def cycles():
            asked.append(1)
            m.read = mock.Mock(side_effect=RuntimeError("the connection was dropped"))
            return None
        m.backend = mock.Mock(cycles=cycles)
        p = calc.CalcProbe.__new__(calc.CalcProbe)
        p.emu, p.addr = m, {"disp": BASE + DISP}
        before = p.done
        m.done += 1                                   # the click was handled
        p.wait_done(before)                           # (raised, before)
        self.assertEqual(asked, [])


class TheDisplay(unittest.TestCase):
    """After a switch the NDA can at once draw the third
    mode's canvas ahead, and the display's text in memory is then that
    mode's: an assertion read it and failed a switch that had worked."""

    def setUp(self):
        self.m = Machine(mode=1, busy=3, drawing=2)
        patcher = mock.patch.object(calc.time, "monotonic", lambda: self.m.clock())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.p = calc.CalcProbe.__new__(calc.CalcProbe)
        self.p.emu, self.p.addr = self.m, {"disp": BASE + DISP, "expr": BASE + DISP}

    def test_the_text_is_the_one_shown_not_the_one_being_drawn_off_screen(self):
        calc.Buttons(self.m, Syms(), self.p)
        self.assertEqual(self.p.display, "0.3333333333")

    def test_text_kept_outside_the_nda_is_read_between_two_looks_at_prebusy(self):
        b = calc.Buttons(self.m, Syms(), self.p)
        self.m.busy = 0
        reads = []
        real = self.m.read

        def read(addr, n):
            if addr >> 16 == 0x07:
                reads.append(len(reads))
                if len(reads) == 1:
                    self.m.busy = 2                   # drawing began just as it was read
                    return b"offscreen\0"
                return b"shown\0"
            return real(addr, n)
        self.m.read = read
        self.assertEqual(b.read_steady(0x070000, 10).split(b"\0")[0], b"shown")

    def test_a_probe_with_no_buttons_reads_as_it_did(self):
        self.m.busy = 0
        self.assertEqual(self.p.display, "0.3333333333")


class TheMenuComesUpLate(unittest.TestCase):
    """Pressed while the NDA is part of the way through
    drawing ahead, the menu is not up (or sized) until that is done;
    the record was read once, found unsized, and the press given up."""

    def setUp(self):
        patcher = mock.patch.object(calc.time, "monotonic", lambda: self.m.clock())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_record_is_waited_for(self):
        self.m = Machine(mode=0)
        self.m.unsized_looks = 3
        buttons(self.m).pick("Mode", "Scientific")
        self.assertEqual(self.m.log, [("press", *at(0)), ("drag", ROW), ("release",)])

    def test_but_not_for_ever(self):
        self.m = Machine(mode=0)
        self.m.unsized_looks = 10 ** 9
        with self.assertRaisesRegex(AssertionError, "10 s after it was pressed"):
            buttons(self.m).pick("Mode", "Scientific")
        self.assertEqual(self.m.log, [("press", *at(0)), ("cancel",)])


class ColdAndWarm(unittest.TestCase):
    """Which kind of switch a pick was is noted while the menu is up.
    It is an observation and can be wrong, so nothing
    passes or fails by it."""

    def setUp(self):
        patcher = mock.patch.object(calc.time, "monotonic", lambda: self.m.clock())
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_each_switch_is_recorded_as_what_it_was_seen_to_be(self):
        self.m = Machine(mode=0)
        b = buttons(self.m)
        b.pick("Mode", "Programmer")
        self.m.true_mode, self.m.valid = 2, [1, 1, 0]
        b.pick("Mode", "Scientific")
        b.pick("Mode", "RPN")                         # (not a mode: nothing to record)
        self.assertEqual(b.switches, [("Programmer", "cold"), ("Scientific", "drawn ahead")])

    def test_warm_waits_for_the_canvas_to_have_been_drawn_ahead(self):
        self.m = Machine(mode=0)
        real = self.m.wait

        def wait(s):
            real(s)
            if self.m.clock.t >= 3:
                self.m.valid = [0, 0, 1]
        self.m.wait = wait
        b = buttons(self.m)
        b.pick("Mode", "Programmer", canvas="warm")
        self.assertGreaterEqual(self.m.clock.t, 3)
        self.assertEqual(b.switches, [("Programmer", "drawn ahead")])

    def test_a_switch_that_was_hoped_cold_and_was_not_is_still_made(self):
        """It used to raise (NotCold) and choose nothing: a check built
        on that failed on a calculator that had done nothing wrong."""
        self.m = Machine(mode=0)
        self.m.valid = [0, 0, 1]
        b = buttons(self.m)
        b.pick("Mode", "Programmer", rest=False)
        self.assertEqual(self.m.log, [("press", *at(0)), ("drag", 2 * ROW), ("release",)])
        self.assertEqual(b.switches, [("Programmer", "drawn ahead")])
        self.assertFalse(hasattr(calc, "NotCold"))

    def test_rest_false_presses_without_resting_on_the_button(self):
        self.m = Machine(mode=0)
        b = buttons(self.m)
        b.pick("Mode", "Programmer")
        self.assertGreater(self.m.rested, 0)
        self.m.true_mode = 2
        b.pick("Mode", "Basic", rest=False)
        self.assertEqual(self.m.rested, 0.0)


class TheSwitchCheck(unittest.TestCase):
    """What test_calc's switch check accepts.  The
    verdict is calc.switched, and what it is given comes from
    Buttons.shown (one reading) and two pictures of the window."""
    PIXELS = bytes(range(1, 201))                     # 10 lines of 20 bytes

    def test_a_number_cut_short_is_not_the_number(self):
        """The check took any string of 1s: 11 switched to 1 passed."""
        ok, why = calc.switched(("1", 2), ("11", 2), self.PIXELS, self.PIXELS)
        self.assertFalse(ok)
        self.assertIn("('1', 2), not ('11', 2)", why)

    def test_the_wrong_mode_is_not_the_mode(self):
        self.assertFalse(calc.switched(("11", 1), ("11", 2), self.PIXELS, self.PIXELS)[0])

    def test_stale_pixels_fail_though_the_number_is_right(self):
        """The pixels were looked at after two more keys had been
        typed, which repaint the display: stale ones passed."""
        stale = bytearray(self.PIXELS)
        stale[65] ^= 0xFF
        stale[108] ^= 0xFF
        ok, why = calc.switched(("11", 2), ("11", 2), bytes(stale), self.PIXELS, rows=10)
        self.assertFalse(ok)
        self.assertIn("2 bytes", why)
        self.assertIn("lines 3 to 5", why)
        self.assertIn("bytes 5 to 8 across", why)

    def test_a_blank_window_is_not_a_drawn_one(self):
        self.assertFalse(calc.switched(("11", 2), ("11", 2), bytes(200), bytes(200))[0])

    def test_all_three_right_passes(self):
        self.assertEqual(calc.switched(("11", 2), ("11", 2), self.PIXELS, self.PIXELS),
                         (True, ""))

    def probe(self, m):
        p = calc.CalcProbe.__new__(calc.CalcProbe)
        p.emu, p.addr = m, {"disp": BASE + DISP, "expr": BASE + DISP}
        return p

    def test_the_mode_and_the_text_come_from_one_reading(self):
        """The text was read steady and Mode live after it: a drawing-
        ahead that began in between gave the right text with the mode
        being drawn, and a correct switch failed."""
        m = Machine(mode=2, busy=0, drawing=1)
        with mock.patch.object(calc.time, "monotonic", lambda: m.clock()):
            p = self.probe(m)
            b = calc.Buttons(m, Syms(), p)
            text = p.display                          # steady: what is on the screen
            m.busy = 5                                # ...and now Scientific is drawn ahead
            self.assertEqual((text, m.word(BASE + A["MODE"])), ("0.3333333333", 1))   # the race
            m.busy = 5
            self.assertEqual(b.shown(), ("0.3333333333", 2))

    def test_text_kept_outside_the_nda_is_read_between_two_looks_at_prebusy(self):
        m = Machine(mode=2, busy=0, drawing=1)
        with mock.patch.object(calc.time, "monotonic", lambda: m.clock()):
            p = self.probe(m)
            p.addr = {"disp": 0x070000}
            b = calc.Buttons(m, Syms(), p)
            reads, real = [], m.read

            def read(addr, n):
                if addr >> 16 == 0x07:
                    reads.append(1)
                    if len(reads) == 1:
                        m.busy = 2                    # drawing began just as it was read
                        return b"offscreen\0".ljust(n, b"\0")
                    return b"12\0".ljust(n, b"\0")
                return real(addr, n)
            m.read = read
            self.assertEqual(b.shown(), ("12", 2))


class ThePin(unittest.TestCase):
    """What reads the gstest pin out of requirements-test.txt
    (harness/gstestdep.py --pin: CI asks it which release's tools to
    fetch, and checks the environment it made against it).  The pin was
    a git URL on a private server, and a README recipe read the commit
    or tag out of it (and once took the pin only if it was a commit).  It is a release on PyPI now, pinned exactly, and nothing
    else is taken for one."""

    def pin(self, *lines):
        import subprocess
        import tempfile
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as d:
            req = Path(d) / "requirements-test.txt"
            req.write_text("# a comment @ nothing\n#   gstest[guest,images]==9.9.9\n"
                           + "\n".join(lines) + "\n")
            return subprocess.run([sys.executable, str(root / "harness" / "gstestdep.py"),
                                   "--pin", str(req)], capture_output=True, text=True)

    def refused(self, *lines):
        r = self.pin(*lines)
        self.assertNotEqual(r.returncode, 0, lines)
        self.assertEqual(r.stdout, "", lines)
        self.assertIn("expected one requirement, gstest[guest,images]==X.Y.Z", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_a_release(self):
        r = self.pin("gstest[guest,images]==0.3.0")
        self.assertEqual((r.returncode, r.stdout), (0, "0.3.0\n"))
        self.assertEqual(self.pin("gstest[guest,images]==1.20.3").stdout, "1.20.3\n")

    def test_a_git_url_is_not_a_pin(self):
        url = "gstest[guest,images] @ git+https://git.example.org/someone/gstest.git@"
        self.refused(url + "0123456789abcdef0123456789abcdef01234567")
        self.refused(url + "v0.2.0")
        self.refused(url + "v0.2.0rc1")
        self.refused("gstest[guest,images] @ git+https://github.com/emdeejay/gstest.git@v0.3.0")

    def test_no_pin_stops_it(self):
        self.refused("gstest[guest,images]")
        self.refused()

    def test_nothing_but_one_exact_release(self):
        for line in ("gstest[guest,images]>=0.3.0", "gstest[guest,images]~=0.3.0",
                     "gstest[guest,images]==0.3.*", "gstest[guest,images]==0.3",
                     "gstest[guest,images]==0.3.0rc1", "gstest[guest,images]==0.3.0.dev1",
                     "gstest[guest,images]==0.3.0,<1", "gstest[guest,images]===0.3.0",
                     "gstest==0.3.0", "gstest[guest]==0.3.0", "gstest[images,guest]==0.3.0",
                     "gstest[guest,images]==0.3.0 --index-url https://example.invalid/simple",
                     "notgstest[guest,images]==0.3.0"):
            with self.subTest(line=line):
                self.refused(line)

    def test_one_requirement_only(self):
        self.refused("gstest[guest,images]==0.3.0", "gstest[guest,images]==0.3.0")
        self.refused("gstest[guest,images]==0.3.0", "gsasm")
        self.refused("--extra-index-url https://example.invalid/simple",
                     "gstest[guest,images]==0.3.0")

    def test_the_file_as_it_is(self):
        import subprocess
        root = Path(__file__).resolve().parent.parent
        r = subprocess.run([sys.executable, str(root / "harness" / "gstestdep.py"), "--pin"],
                           cwd=root, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, "0.3.0\n"), r.stderr)

    # the CI workflow, which a published tree does not have (its directory is
    # left out of one; the name is put together here so that this file does not
    # hold it whole: tools/check_public.py)
    CI = Path("." + "for" + "gejo") / "workflows" / "ci.yml"

    def test_ci_and_the_readme_take_gstest_from_the_pin(self):
        """No private gstest, no token and no clone of it in CI or in the
        README's commands: the package is public, and its own command
        builds the emulator.  A tree with no CI workflow (a published
        one) is held to the rest."""
        root = Path(__file__).resolve().parent.parent
        has_ci = (root / self.CI).exists()
        if not has_ci:                       # (the whole directory is gone, or this is wrong)
            self.assertFalse((root / self.CI.parts[0]).exists())
        for name in ([str(self.CI)] if has_ci else []) + ["README.md", "requirements-test.txt"]:
            text = "\n".join(ln for ln in (root / name).read_text().splitlines()
                             if name != "requirements-test.txt" or not ln.startswith("#"))
            with self.subTest(file=name):
                self.assertNotIn("READ_TOKEN", text)
                self.assertNotIn("gstest.git@", text)
                self.assertNotIn("git+", text)
                self.assertNotIn("extraheader", text)
                self.assertNotIn("8088fa7b", text)
        readme = (root / "README.md").read_text()
        self.assertIn("gstest emulator build", readme)
        if not has_ci:
            return
        ci = (root / self.CI).read_text()
        self.assertNotIn("secrets.", ci)
        self.assertIn("harness/gstestdep.py --pin", ci)
        self.assertIn("gstest emulator build", ci)
        self.assertIn("uv pip install --python .venv/bin/python -r requirements-test.txt", ci)
        self.assertIn("python3 tests/test_depend.py", ci)
        self.assertIn("python3 tests/test_harness.py", ci)


class ThePublicCheck(unittest.TestCase):
    """tools/check_public.py: what is private to the project is found in
    a tree, by file, line and rule, and never printed.  (Every private
    word here is put together from pieces, as the tool's own are: this
    file is in the tree the tool checks.)"""

    TOOL = Path(__file__).resolve().parent.parent / "tools" / "check_public.py"
    # (the rule, a line that breaks it, the private text in that line)
    CASES = (("review-tool", "found by Co" + "dex, then repaired", "Co" + "dex"),
             ("ticket-id", "before GS" + "TEST-12 this was typed", "GS" + "TEST-12"),
             ("review-round", "the second look, rou" + "nd 3: a count", "rou" + "nd 3"),
             ("review-number", "Rev" + "iew #4: the import", "Rev" + "iew #4"),
             ("private-pull-request", "as P" + "R #5 said", "P" + "R #5"),
             ("private-pull-request", "on pull " + "request #2 it", "pull " + "request #2"),
             ("private-commit", "pinned before, 59" + "51016, which", "59" + "51016"),
             ("private-forge", "a private For" + "gejo, at a commit", "For" + "gejo"),
             ("home-path", "it is in /Us" + "ers/someone/src/x", "/Us" + "ers/someone"),
             ("home-path", "left in /ho" + "me/someone/x", "/ho" + "me/someone"))

    def run_tool(self, *args):
        import subprocess
        return subprocess.run([sys.executable, str(self.TOOL), *map(str, args)],
                              capture_output=True, text=True)

    def tree(self, files):
        import tempfile
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for name, text in files.items():
            path = Path(d.name) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        return Path(d.name)

    def test_a_clean_tree(self):
        root = self.tree({"README.md": "A calculator.\nSee pull request\n[#262] upstream.\n",
                          "src/a.aii": "* a round of 3 keys; the review found 4\n"})
        r = self.run_tool(root)
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)
        self.assertIn("the private names were not looked for", r.stderr)

    def test_each_rule_names_the_file_the_line_and_itself_and_not_the_text(self):
        for rule, line, private in self.CASES:
            with self.subTest(rule=rule, line=len(line)):
                root = self.tree({"tests/a.py": "# one\n# two\n# " + line + "\n# four\n",
                                  "ok.txt": "nothing\n"})
                r = self.run_tool(root)
                self.assertEqual(r.returncode, 1, r.stderr)
                self.assertEqual(r.stdout, f"tests/a.py:3: {rule}\n")
                self.assertNotIn(private.lower(), (r.stdout + r.stderr).lower())

    def test_in_any_case(self):
        for rule, line, private in self.CASES[:2]:
            root = self.tree({"a.txt": line.upper() + "\n"})
            self.assertEqual(self.run_tool(root).stdout, f"a.txt:1: {rule}\n")

    def test_the_ci_directory_is_not_looked_in_and_nothing_else_is_let_off(self):
        ci = "." + "for" + "gejo"
        bad = self.CASES[0][1] + "\n"
        root = self.tree({f"{ci}/workflows/ci.yml": bad, "README.md": "fine\n"})
        self.assertEqual(self.run_tool(root).returncode, 0)
        root = self.tree({f"{ci}/workflows/ci.yml": bad, "README.md": f"see {ci}/workflows\n",
                          ".hidden/x": bad, "docs/deep/er/y.md": "ok\n" + bad})
        r = self.run_tool(root)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.splitlines(), [".hidden/x:1: review-tool",
                                                 "README.md:1: private-forge",
                                                 "docs/deep/er/y.md:2: review-tool"])

    def test_the_names_file(self):
        names = self.tree({"names.txt": "# a comment\ndomain exampleprivate\n\n"
                                        "machine boxname   # the build box\nuser zed\n"})
        root = self.tree({"a.txt": "at git.ExamplePrivate.net\non BOXNAME-2 it ran\n"
                                   "zed/project, by zed\nzedekiah and razed are words\n",
                          "b.txt": "clean\n"})
        r = self.run_tool(root, "--names", names / "names.txt")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.splitlines(), ["a.txt:1: private-domain", "a.txt:2: private-machine",
                                                 "a.txt:3: private-user"])
        for private in ("exampleprivate", "boxname", "zed"):
            self.assertNotIn(private, (r.stdout + r.stderr).lower().replace("a.txt", ""))
        self.assertNotIn("were not looked for", r.stderr)
        self.assertEqual(self.run_tool(root).returncode, 0)        # (without them: not found)

    def test_a_file_named_for_something_private(self):
        root = self.tree({"notes/co" + "dex.md": "fine\n"})
        r = self.run_tool(root)
        self.assertEqual(r.returncode, 1)
        self.assertRegex(r.stdout, r"\Anotes/\S+\.md:0: review-tool\n\Z")

    def test_what_cannot_be_read_is_an_error_and_not_a_pass(self):
        root = self.tree({"a.txt": "fine\n"})
        self.assertEqual(self.run_tool(root / "no-such-directory").returncode, 2)
        self.assertEqual(self.run_tool(root, "--names", root / "no-such-file").returncode, 2)
        bad = self.tree({"names.txt": "host something\n"})
        r = self.run_tool(root, "--names", bad / "names.txt")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("something", r.stderr)

    def test_this_tree(self):
        """The checkout itself, by the rules that are built in (the
        private names are the maintainer's to check, with --names)."""
        r = self.run_tool(self.TOOL.parent.parent)
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)


class TheBenchmark(unittest.TestCase):
    def test_a_cycle_count_that_is_not_one_is_not_printed_as_a_measurement(self):
        import bench_redraw

        class Backend:
            def run_to(self, addr):
                return {"pc": addr, "cycles": 0}      # (gstest's answer when it had no
                                                      # reading to count from)
        emu = mock.Mock(backend=Backend())
        with self.assertRaisesRegex(AssertionError, "no cycle count"):
            bench_redraw.run_to(emu, 0x041234, "HandleKey")

    def test_a_real_count_is_returned(self):
        import bench_redraw

        class Backend:
            def run_to(self, addr):
                return {"pc": addr, "cycles": 5120}
        self.assertEqual(bench_redraw.run_to(mock.Mock(backend=Backend()), 0x041234, "x"), 5120)


if __name__ == "__main__":
    unittest.main()
