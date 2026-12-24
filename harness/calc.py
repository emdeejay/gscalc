"""The calculator, as the window tests need it: its disks, where it is
in the Apple menu, its label map, and its state and keypad read out of
emulated memory.

Everything that drives the machine is gstest's desktop driver
(gstest.desktop: https://github.com/emdeejay/gstest).  The `emu`
these functions and classes are given is a gstest.desktop.Desktop;
nothing here talks to an emulator.

The NDA keeps 8-byte tags in front of its display string ('CaLcDiSp')
and expression line ('CaLcExPr'); we find them once by scanning RAM.
"""
import contextlib
import time
from pathlib import Path

from .gstestdep import need_gstest, GstestProblem

try:
    need_gstest()
except GstestProblem as e:          # (missing, or too old: say so plainly)
    raise SystemExit(f"the window tests need gstest: {e}") from e
from gstest import desktop          # noqa: E402
from gstest.symbols import SymMap   # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DISK = ROOT / "build" / "calc.po"
DISK320 = ROOT / "build" / "calc320.po"            # Host320 as System/Start
DISK320_NOFM = ROOT / "build" / "calc320nofm.po"   # ...without the Font Manager
SHOTS = ROOT / "build" / "shots"
MAP = ROOT / "build" / "calc.map"                  # (written by build.py)

# Where the Apple menu and its Calculator item are: in the Finder (640
# mode), and in Host320 (320 mode, About Host320 and a divider first).
# "host640" is Host320 after its Switch Mode.
APPLE_MENU = {640: ((20, 5), (50, 53)), 320: ((8, 5), (30, 40)),
              "host640": ((22, 5), (60, 40))}
# Host320's File > Switch Mode, in the mode it is leaving.
SWITCH_MENU = {320: ((45, 5), (60, 18)), 640: ((52, 5), (70, 18))}

CMD = "\x11"            # in type_keys: hold Open-Apple for the next key

TAGS = {"disp": b"CaLcDiSp", "expr": b"CaLcExPr"}


# ---- a session: boot a disk, open the calculator ---------------------------
def open_calculator(disk=DISK, settle=20, mode=640):
    """Boot `disk` and choose Calculator from the Apple menu
    -> the gstest.desktop.Desktop it is running in."""
    emu = desktop.launch(str(disk), settle=settle, name="Calculator tests")
    try:
        reopen(emu, mode)
    except BaseException:
        emu.close()
        raise
    return emu


def reopen(emu, mode=640, settle=2.0):
    """Choose Calculator from the Apple menu."""
    title, item = APPLE_MENU[mode]
    emu.menu(title).choose(item, settle=settle)


def switch_mode(emu, now):
    """Host320: restart the tools in the other screen mode."""
    title, item = SWITCH_MENU[now]
    emu.menu(title).choose(item, settle=8.0)
    emu.screen_changed()    # (a new screen: the pointer is fitted to it again)


def shot(emu, name):
    """Save the screen as build/shots/<name>.png -> the file's path."""
    path = SHOTS / f"{name}.png"
    emu.screenshot(path)
    return str(path)


def type_keys(emu, text, hold=0.03, gap=0.03):
    """Type `text` as key presses.  CMD ('\\x11') holds Open-Apple
    down for the key after it."""
    cmd = False
    for ch in text:
        if ch == CMD:
            cmd = True
            continue
        emu.keyboard.press("OpenApple+" + ch if cmd else ch, hold)
        cmd = False
        emu.wait(gap)


def type_text(emu, text, settle=0.6):
    type_keys(emu, text)
    emu.wait(settle)


# ---- the label map ------------------------------------------------------------
def Syms(base):
    """build/calc.map at the address the NDA is loaded at
    -> a gstest.symbols.SymMap."""
    return SymMap(MAP, base)


def find_base(emu, bank_range=range(0, 0x20)):
    """Locate DAAction's prologue+DP check to recover the load base."""
    sig = bytes([0x8B, 0x4B, 0xAB, 0x0B, 0x48, 0xAD])
    at = emu.memory.find(sig, bank_range)
    return None if at is None else at - Syms(0).by["DAACTION"]


class StillDrawing(RuntimeError):
    """The NDA never stopped drawing canvases ahead for long enough to be
    read (Buttons._steady)."""


def switched(shown, want, pixels, own, rows=0):
    """Did a mode switch leave what it should?  -> (ok, why not).

    `shown`: (the display's text, Mode) after the switch, from one
    reading (Buttons.shown).  `want`: the same, exactly as expected.
    `pixels`: the window as the switch left it, before anything else
    was typed.  `own`: the window as the mode draws it from nothing
    with the same number in it.  All three have to agree: the mode, the
    number, and every pixel.  `rows`: how many screen lines the
    pictures are (to say where they differ)."""
    if tuple(shown) != tuple(want):
        return False, f"shows {tuple(shown)}, not {tuple(want)}"
    if not any(pixels):
        return False, "the window is blank"
    if pixels != own:
        bad = [i for i, (a, b) in enumerate(zip(pixels, own)) if a != b]
        n = len(bad) + abs(len(pixels) - len(own))
        where = ""
        if bad and rows and len(pixels) == len(own) and len(pixels) % rows == 0:
            per = len(pixels) // rows
            where = (f" (lines {bad[0] // per} to {bad[-1] // per} of the window, bytes "
                     f"{min(i % per for i in bad)} to {max(i % per for i in bad)} across)")
        return False, f"{n} bytes of the window are not as the mode itself draws them{where}"
    return True, ""


class CalcProbe:
    def __init__(self, emu, banks=range(0x00, 0x80)):
        self.emu = emu
        self.addr = {}
        for bank in banks:
            try:
                data = emu.memory.read_ram(bank << 16, 0x10000)
            except Exception:
                continue
            for name, tag in TAGS.items():
                i = data.find(tag)
                if i >= 0 and name not in self.addr:
                    self.addr[name] = (bank << 16) + i + len(tag)
            if len(self.addr) == len(TAGS):
                break
        if len(self.addr) != len(TAGS):
            raise RuntimeError(f"calculator tags not found: {self.addr}")

    #: Buttons.read_steady, once there is a Buttons: a read taken while the
    #: NDA is not drawing another mode's canvas ahead
    steady_read = None

    def cstr(self, name, n=80):
        """The NDA's text `name`, as shown.  While the NDA draws another
        mode's canvas ahead (nda.aii, PreRender) the display's text in
        memory is that mode's, for most of a second: a read then would
        be of something that is on no screen.  So it is read when
        PreBusy is clear (Buttons.read_steady)."""
        if self.steady_read is not None:
            b = self.steady_read(self.addr[name], n)
        else:
            b = self.emu.memory.read(self.addr[name], n)
        return b.split(b"\0", 1)[0].decode("mac_roman")

    @property
    def display(self):
        return self.cstr("disp")

    @property
    def expr(self):
        return self.cstr("expr", 170)

    @property
    def done(self):
        """Count of key/click events the NDA has finished handling."""
        return self.emu.memory.word(self.addr["disp"] - 10)

    def wait_done(self, before, timeout=20):
        """Wait for the NDA to have handled an event.  Nothing is asked
        of the machine here but that: a diagnosis is made only once the
        wait has failed (a question that went unanswered would cost the
        connection, and fail an event that had been handled)."""
        t0 = time.monotonic()
        while self.done == before:
            if time.monotonic() - t0 > timeout:
                # (the message begins as it always has; what follows tells a machine
                # the host did not run from one that ran and took no notice)
                raise TimeoutError("calculator never handled the event" + self._stuck())
            self.emu.wait(0.002)                 # (each look already waits a frame)

    def _cycles(self):
        backend = getattr(self.emu, "backend", None)
        try:
            return backend.cycles() if backend is not None else None
        except Exception:      # noqa: BLE001  (a diagnosis must not be what fails)
            return None

    STUCK_SAMPLE = 0.5

    def _stuck(self):
        """What the machine is doing now that an event has gone
        unhandled, for the message: whether it runs, where the pointer
        is, where it is."""
        out = []
        try:
            c0 = self._cycles()
            self.emu.wait(self.STUCK_SAMPLE)
            c1 = self._cycles()
            if c0 is not None and c1 is not None:
                out.append(f"the machine ran {c1 - c0:,} cycles in the next "
                           f"{self.STUCK_SAMPLE} s")
            else:
                out.append("the machine's cycle count could not be read")
            out.append(f"pointer at {self.emu.mouse.position()}")
            regs = self.emu.backend.registers() or {}
            if "pc" in regs:
                out.append(f"pc {regs['pc']:06X}")
        except Exception:      # noqa: BLE001
            pass
        return " (" + "; ".join(out) + ")" if out else ""

    def keys(self, text):
        """Type one key at a time, each waiting until the NDA has handled
        it: the ADB queue drops keys typed ahead of a busy machine."""
        for ch in text:
            before = self.done
            type_keys(self.emu, ch)
            self.wait_done(before)

    def settle(self, quiet=4, step=0.25, timeout=30):
        """Wait until display and expression stop changing (the typed keys
        sit in the Event Manager queue until the Finder's loop gets to them)."""
        last, same, t0 = None, 0, time.monotonic()
        while same < quiet and time.monotonic() - t0 < timeout:
            self.emu.wait(step)
            self.emu.unwedge()
            cur = (self.display, self.expr)
            same = same + 1 if cur == last else 0
            last = cur


class Buttons:
    """The calculator's live keypad, read from emulated memory: each
    button's label and its global (screen) rectangle, so tests can click
    by label in whatever mode the calculator is in."""

    def __init__(self, emu, syms, probe=None):
        self.emu, self.syms, self.probe = emu, syms, probe
        #: every mode chosen with pick: (item, "cold" or "drawn ahead")
        self.switches = []
        if probe is not None:
            probe.steady_read = self.read_steady

    @property
    def is320(self):
        """The NDA is in 320 mode: its button rectangles stay in 640-mode
        pixels, and the screen has half as many across."""
        return bool(self.emu.memory.word(self.syms.addr("Is320")) & 0x8000)

    def _cstr(self, addr, n=12):
        return self.emu.memory.read(addr, n).split(b"\0", 1)[0].decode("mac_roman")

    def origin(self):
        """Global (h, v) of the window's content (0,0)."""
        win = self.emu.memory.long(self.syms.addr("WinPtr")) & 0xFFFFFF
        b = self.emu.memory.read(win + 8, 4)            # LocInfo boundsRect top, left
        top = int.from_bytes(b[0:2], "little", signed=True)
        left = int.from_bytes(b[2:4], "little", signed=True)
        return -left, -top

    def table(self):
        bank = self.syms.base & 0xFF0000
        p = bank | self.emu.memory.word(self.syms.addr("CurBtns"))
        out = []
        while True:
            rec = self.emu.memory.read(p, 18)
            w = [int.from_bytes(rec[i:i + 2], "little") for i in range(0, 18, 2)]
            if w[0] == 0xFFFF:
                return out
            top, left, bottom, right, a1, a2, style, l1, l2 = w
            out.append(dict(rect=(top, left, bottom, right), label=self._cstr(bank | l1),
                            label2=self._cstr(bank | l2), act=a1, act2=a2, style=style))
            p += 18

    @contextlib.contextmanager
    def _steady(self, timeout=60):
        """One reading of the NDA's memory, taken while it is not drawing
        ahead; reads inside the block see that reading.

        When idle the NDA draws the other modes' canvases off screen
        (nda.aii, PreRender), and while it draws one, Mode, the keypad
        (CurBtns) and the window's size in memory are that mode's and
        not the one shown; PreBusy is set for exactly that long.  So
        what a click is aimed with has to come from a reading in which
        PreBusy is clear, and all of it from the same one: a reading
        taken a moment after PreBusy was seen clear may be of the next
        canvas being drawn.

        This does not wait for the canvases to have been drawn, only
        for a moment between them: a test can still get to a mode
        before its canvas has been drawn ahead.  StillDrawing if no
        such moment comes within `timeout` seconds; nothing is clicked
        on a guess."""
        span = (self.syms.base, self.syms.offs[-1])
        if "PREBUSY" not in self.syms.by:
            with self.emu.memory.frozen(*span):
                yield
            return
        busy, t0 = self.syms.addr("PreBusy"), time.monotonic()
        while True:
            with self.emu.memory.frozen(*span):
                if not self.emu.memory.word(busy):
                    yield
                    return
            if time.monotonic() - t0 > timeout:
                raise StillDrawing(
                    f"the calculator was still drawing another mode's canvas ahead after "
                    f"{timeout} s (PreBusy never clear): its Mode and keypad in memory are "
                    "not the ones shown, so nothing was clicked")
            self.emu.wait(0.02)

    def read_steady(self, addr, n):
        """`n` bytes at `addr`, as they are while the NDA is not drawing
        ahead.  Inside the NDA they come from _steady's one reading.
        Outside it they are read after PreBusy was seen clear and
        accepted if it is clear after as well: drawing a canvas takes
        many times longer than two reads, so it cannot have come and
        gone between them."""
        lo, hi = self.syms.base, self.syms.base + self.syms.offs[-1]
        if "PREBUSY" not in self.syms.by:
            return self.emu.memory.read(addr, n)
        busy, t0 = self.syms.addr("PreBusy"), time.monotonic()
        while True:
            with self._steady():
                data = self.emu.memory.read(addr, n)
                if lo <= addr and addr + n <= hi:
                    return data
            if not self.emu.memory.word(busy):
                return data
            if time.monotonic() - t0 > 60:
                raise StillDrawing("the calculator's text could not be read between two of "
                                   "its drawings-ahead in 60 s")

    def shown(self, timeout=60):
        """(the display's text, Mode) as they are on the screen: both
        from one reading taken while the NDA is not drawing ahead.  Read
        one after the other, a drawing-ahead that began in between
        would give the mode being drawn with the text that is shown."""
        mode_at, disp = self.syms.addr("Mode"), self.probe.addr["disp"]
        lo, hi = self.syms.base, self.syms.base + self.syms.offs[-1]
        busy = self.syms.addr("PreBusy") if "PREBUSY" in self.syms.by else None
        t0 = time.monotonic()
        while True:
            with self._steady():
                mode = self.emu.memory.word(mode_at)
                text = self.emu.memory.read(disp, 80)
            if (lo <= disp and disp + 80 <= hi) or busy is None \
                    or not self.emu.memory.word(busy):
                return text.split(b"\0", 1)[0].decode("mac_roman"), mode
            if time.monotonic() - t0 > timeout:
                raise StillDrawing("the display and the mode could not be read between two "
                                   f"of the calculator's drawings-ahead in {timeout} s")

    def aim(self, label, between=None, step=30):
        """Put the pointer on button `label` and leave it there.
        `between`: called before each `step` pixels of the way (to
        keep the calculator from being idle while the pointer walks)."""
        with self._steady():
            h0, v0 = self.origin()
            hits = [b for b in self.table() if b["label"] == label]
            if not hits:
                raise KeyError(f"no button {label!r}")
            top, left, bottom, right = hits[0]["rect"]
            x = (left + right) // 2
            if self.is320:
                x //= 2
        x1, y1 = h0 + x, v0 + (top + bottom) // 2
        if between is not None:
            x0, y0 = self.emu.mouse.position()
            n = max(abs(x1 - x0), abs(y1 - y0)) // step
            for i in range(1, n + 1):
                between()
                self.emu.mouse.move(x0 + (x1 - x0) * i // (n + 1), y0 + (y1 - y0) * i // (n + 1))
            between()
        self.emu.mouse.move(x1, y1)

    def _canvas_drawn(self, mode):
        """Has `mode`'s canvas been drawn (nda.aii, CanValM)?  None if
        this build has no such thing."""
        if "CANVALM" not in self.syms.by:
            return None
        return bool(self.emu.memory.word(self.syms.addr("CanValM") + 2 * mode))

    def _wait_drawn_ahead(self, mode, timeout=60):
        """Wait until `mode`'s canvas has been drawn ahead."""
        t0 = time.monotonic()
        while True:
            with self._steady():
                if self._canvas_drawn(mode) is not False:
                    return
            if time.monotonic() - t0 > timeout:
                raise StillDrawing(f"the calculator had not drawn mode {mode}'s canvas ahead "
                                   f"after {timeout} s")
            self.emu.wait(0.05)

    MENU_WAIT = 10        # seconds for the Mode menu to be up and sized, once pressed

    def _sized_menu(self, item):
        """The Mode menu's record, once the Menu Manager has sized it.
        The press is not acted on at once: the NDA may be part of the
        way through drawing a canvas ahead (most of a second), and the
        menu is neither up nor sized until it has finished.  So the
        record is looked at until it is a sized menu, for MENU_WAIT
        seconds; one that is sized and is not the Mode menu fails now."""
        t0 = time.monotonic()
        while True:
            menu = self.emu.menu_record(self.emu.memory.long(self.syms.addr("ModeMenuH")))
            if menu.items == len(self.MENU) and menu.item_height > 0:
                return menu
            unsized = menu.items in (0, len(self.MENU)) and menu.height == 0
            if not unsized or time.monotonic() - t0 > self.MENU_WAIT:
                raise AssertionError(
                    f"the Mode menu's record is not a sized menu of {len(self.MENU)} items "
                    f"(it has {menu.items}, and is {menu.height} pixels high"
                    + (f", {self.MENU_WAIT} s after it was pressed" if unsized else "")
                    + f"): {item!r} was not chosen")
            self.emu.wait(0.05)

    def click(self, label, nth=0):
        with self._steady():                                  # (one read, not 150)
            h0, v0 = self.origin()
            hits = [b for b in self.table() if b["label"] == label]
            if len(hits) <= nth:
                raise KeyError(f"no button {label!r}; have {[b['label'] for b in self.table()]}")
            top, left, bottom, right = hits[nth]["rect"]
            x = (left + right) // 2
            if self.is320:
                x //= 2
            before = self.probe.done if self.probe else None
        self.emu.mouse.click(h0 + x, v0 + (top + bottom) // 2, settle=0.05)
        if self.probe:
            self.probe.wait_done(before)

    MODES = ("Basic", "Scientific", "Programmer", "Classic")
    MENU = MODES + ("-", "RPN")          # the Mode menu's items, top to bottom

    def pick(self, label, item, canvas=None, rest=True):
        """Choose `item` from the pop-up menu button `label` (the Mode
        menu): press on it, drag to the item, release.  The menu opens
        with the current mode's item over the button, so the drag is
        (target - current) item heights; the item height is read from
        the menu record once the Menu Manager has sized it.  If the
        record is not a sized menu of the items expected, the button is
        let go where it was pressed (no choice) and this fails: a drag
        of a guessed distance would click something, and the test
        would go on as if it had chosen.

        A switch to a mode whose canvas the NDA has already drawn ahead
        only copies it; one to a mode it has not, draws it then.  Which
        of the two a switch is depends on how long the NDA was idle
        before it.  `switches` records what was seen of it: the canvas's
        state once the menu's record was sized.  That is an observation
        for the log and nothing to assert on: the record may have been
        sized by an earlier pop-up, and looked at before the calculator
        had opened this one (so before it had stopped drawing ahead);
        and a canvas that has been drawn is still drawn again if the
        window's layout has changed since.  Nothing here fails for which
        of the two it was.

        `canvas="warm"` waits for the canvas to have been drawn ahead
        before pressing, and `rest=False` presses without resting on
        the button first: two ways of making one kind likelier."""
        want = self.MENU.index(item)
        if canvas == "warm" and want < len(self.MODES):
            self._wait_drawn_ahead(want)
        with self._steady():    # (where the button is, and Mode: the mode shown)
            h0, v0 = self.origin()
            hits = [b for b in self.table() if b["label"] == label]
            if not hits:
                raise KeyError(f"no button {label!r}")
            top, left, bottom, right = hits[0]["rect"]
            x = (left + right) // 2
            if self.is320:
                x //= 2
            x, y = h0 + x, v0 + (top + bottom) // 2
            cur = self.emu.memory.word(self.syms.addr("Mode"))
            before = self.probe.done if self.probe else None
        pop = self.emu.popup((x, y))
        pop = pop.open() if rest else pop.open(before=0.0)
        try:
            menu = self._sized_menu(item)
            if want < len(self.MODES) and want != cur:
                drawn = self._canvas_drawn(want)
                if drawn is not None:
                    self.switches.append((item, "drawn ahead" if drawn else "cold"))
            pop.move_by((want - cur) * menu.item_height)
        except BaseException as e:
            pop.cancel(e)
            raise
        pop.release()
        if self.probe:
            self.probe.wait_done(before)

    # Programmer's bit field (draw.aii BitXY, layout.aii): bit 63 is the
    # top row's first digit; groups of four, GrpPitch apart.
    BITS_TOP, BIT_PITCH, GRP_PITCH, BIT_ROW_H, MARGIN = 48, 11, 49, 11, 8

    def click_bit(self, bit):
        """Click bit `bit` (0 = least significant) of Programmer's bit
        field (640 mode only)."""
        i = 63 - bit
        x = self.MARGIN + 2 + ((i & 31) >> 2) * self.GRP_PITCH + (i & 3) * self.BIT_PITCH
        y = self.BITS_TOP + (self.BIT_ROW_H if i >= 32 else 0)
        with self._steady():
            h0, v0 = self.origin()
            before = self.probe.done if self.probe else None
        self.emu.mouse.click(h0 + x + self.BIT_PITCH // 2 - 2, v0 + y + self.BIT_ROW_H // 2,
                       settle=0.05)
        if self.probe:
            self.probe.wait_done(before)
