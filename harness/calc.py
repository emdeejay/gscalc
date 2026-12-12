"""Read the calculator's state out of emulated memory.

The NDA keeps 8-byte tags in front of its display string ('CaLcDiSp')
and expression line ('CaLcExPr'); we find them once by scanning RAM.
"""
import time

TAGS = {"disp": b"CaLcDiSp", "expr": b"CaLcExPr"}

# If anything reads the IWM motor switches behind the ROM's back (see
# Emu.peek_ram), ROM03's SELIWM ($FF/5B66) waits for the /ENBL status bit
# forever.  Hitting the motor-off switch frees it; kept as a safety net.
WEDGE = range(0xFF5B66, 0xFF5B79)


def unwedge(emu) -> bool:
    if emu.regs()["full_pc"] in WEDGE:
        emu.poke(0xC0E8, b"\0")
        return True
    return False


class CalcProbe:
    def __init__(self, emu, banks=range(0x00, 0x80)):
        self.emu = emu
        self.addr = {}
        for bank in banks:
            try:
                data = emu.peek_ram(bank << 16, 0x10000)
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

    def cstr(self, name, n=80):
        b = self.emu.peek(self.addr[name], n)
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
        return self.emu.peek_word(self.addr["disp"] - 10)

    def wait_done(self, before, timeout=20):
        t0 = time.monotonic()
        while self.done == before:
            if time.monotonic() - t0 > timeout:
                raise TimeoutError("calculator never handled the event")
            time.sleep(0.002)                 # (each look already waits a frame)

    def keys(self, text):
        """Type one key at a time, each waiting until the NDA has handled
        it: the ADB queue drops keys typed ahead of a busy machine."""
        for ch in text:
            before = self.done
            self.emu.type(ch)
            self.wait_done(before)

    def settle(self, quiet=4, step=0.25, timeout=30):
        """Wait until display and expression stop changing (the typed keys
        sit in the Event Manager queue until the Finder's loop gets to them)."""
        last, same, t0 = None, 0, time.monotonic()
        while same < quiet and time.monotonic() - t0 < timeout:
            time.sleep(step)
            unwedge(self.emu)
            cur = (self.display, self.expr)
            same = same + 1 if cur == last else 0
            last = cur


class Buttons:
    """The calculator's live keypad, read from emulated memory: each
    button's label and its global (screen) rectangle, so tests can click
    by label in whatever mode the calculator is in."""

    def __init__(self, emu, syms, probe=None):
        self.emu, self.syms, self.probe = emu, syms, probe

    @property
    def is320(self):
        """The NDA is in 320 mode: its button rectangles stay in 640-mode
        pixels, and the screen has half as many across."""
        return bool(self.emu.peek_word(self.syms.addr("Is320")) & 0x8000)

    def _cstr(self, addr, n=12):
        return self.emu.peek(addr, n).split(b"\0", 1)[0].decode("mac_roman")

    def origin(self):
        """Global (h, v) of the window's content (0,0)."""
        win = self.emu.peek_long(self.syms.addr("WinPtr")) & 0xFFFFFF
        b = self.emu.peek(win + 8, 4)            # LocInfo boundsRect top, left
        top = int.from_bytes(b[0:2], "little", signed=True)
        left = int.from_bytes(b[2:4], "little", signed=True)
        return -left, -top

    def table(self):
        bank = self.syms.base & 0xFF0000
        p = bank | self.emu.peek_word(self.syms.addr("CurBtns"))
        out = []
        while True:
            rec = self.emu.peek(p, 18)
            w = [int.from_bytes(rec[i:i + 2], "little") for i in range(0, 18, 2)]
            if w[0] == 0xFFFF:
                return out
            top, left, bottom, right, a1, a2, style, l1, l2 = w
            out.append(dict(rect=(top, left, bottom, right), label=self._cstr(bank | l1),
                            label2=self._cstr(bank | l2), act=a1, act2=a2, style=style))
            p += 18

    def _idle(self, timeout=60):
        """Wait out the NDA's idle drawing of another mode's canvas: while
        it lasts, the keypad in memory is that mode's, not the one shown."""
        if "PREBUSY" not in self.syms.by:
            return
        a, t0 = self.syms.addr("PreBusy"), time.monotonic()
        while self.emu.peek_word(a) and time.monotonic() - t0 < timeout:
            time.sleep(0.02)

    def click(self, label, nth=0):
        self._idle()
        with self.emu.frozen(self.syms.base, self.syms.offs[-1]):    # (one read, not 150)
            h0, v0 = self.origin()
            hits = [b for b in self.table() if b["label"] == label]
            if len(hits) <= nth:
                raise KeyError(f"no button {label!r}; have {[b['label'] for b in self.table()]}")
            top, left, bottom, right = hits[nth]["rect"]
            x = (left + right) // 2
            if self.is320:
                x //= 2
            before = self.probe.done if self.probe else None
        self.emu.click(h0 + x, v0 + (top + bottom) // 2, settle=0.05)
        if self.probe:
            self.probe.wait_done(before)

    MODES = ("Basic", "Scientific", "Programmer")

    def pick(self, label, item):
        """Choose `item` from the pop-up menu button `label` (the Mode
        menu): press on it, drag to the item, release.  The menu opens
        with the current mode's item over the button, so the drag is
        (target - current) item heights; the item height is read from
        the menu record once the Menu Manager has sized it."""
        h0, v0 = self.origin()
        hits = [b for b in self.table() if b["label"] == label]
        if not hits:
            raise KeyError(f"no button {label!r}")
        top, left, bottom, right = hits[0]["rect"]
        x = (left + right) // 2
        if self.is320:
            x //= 2
        x, y = h0 + x, v0 + (top + bottom) // 2
        cur = self.emu.peek_word(self.syms.addr("Mode"))
        want = self.MODES.index(item)
        before = self.probe.done if self.probe else None
        self.emu.mouse_to(x, y)
        time.sleep(0.2)
        self.emu.mouse_button(True)
        time.sleep(0.8)                       # the menu is up and sized
        h = self.emu.peek_long(self.syms.addr("ModeMenuH")) & 0xFFFFFF
        m = self.emu.peek_long(h) & 0xFFFFFF
        height = self.emu.peek_word(m + 4)
        n = self.emu.peek_word(m + 12)
        step = height // n
        ty = y + (want - cur) * step
        for i in range(1, 5):
            self.emu.mouse_to(x + 4 * i, y + (ty - y) * i // 4)
            time.sleep(0.08)
        time.sleep(0.3)
        self.emu.mouse_button(False)
        time.sleep(0.4)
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
        self._idle()
        h0, v0 = self.origin()
        before = self.probe.done if self.probe else None
        self.emu.click(h0 + x + self.BIT_PITCH // 2 - 2, v0 + y + self.BIT_ROW_H // 2,
                       settle=0.05)
        if self.probe:
            self.probe.wait_done(before)


def screen_bytes(emu, left, top, right, bottom):
    """The screen's bytes for a rectangle given in 640-mode pixels (four
    to a byte), row by row: for comparing what is drawn, not decoding it."""
    n = (right - left + 3) // 4
    block = emu.peek(0xE12000 + top * 160, (bottom - top) * 160)      # (one read)
    out = bytearray()
    for y in range(bottom - top):
        out += block[y * 160 + left // 4:y * 160 + left // 4 + n]
    return bytes(out)
