"""What the calculator's test programs share: a `Calc` that drives the
NDA in the emulator, puts it in a known state, records which buttons
and keys a run has exercised, grabs the window's pixels, and checks the
invariants that should hold after any event.
"""
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from harness.session import open_calculator, reopen, shot, DISK   # noqa: E402,F401
from harness.calc import CalcProbe, Buttons, screen_bytes          # noqa: E402
from harness.emu import EmuError                                   # noqa: E402
from harness.trace import Syms, find_base                          # noqa: E402

DEL = "\x7f"
ESC = "\x1b"            # clears in every mode ("c" is a digit in hex)
CMD = "\x11"            # Emu.type: hold Open-Apple for the next character
COPY, PASTE = CMD + "c", CMD + "v"
TOKEN = re.compile(r"\{([^}]*)\}|(.)", re.S)
MODES = ("Basic", "Scientific", "Programmer")
BASES = {"HEX": 16, "DEC": 10, "OCT": 8}

# 2nd-layer functions: the key that carries each
SECOND = {"asin": "sin", "acos": "cos", "atan": "tan", "asinh": "sinh", "acosh": "cosh",
          "atanh": "tanh", "2^x": "10^x", "log2": "log", "y^x": "e^x", "logy": "ln"}

FLOAT_RE = re.compile(r"^-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?(e-?\d{1,4})?$")
ENTRY_RE = re.compile(r"^-?(\d{1,3}(,\d{3})+|\d+)(\.\d*)?(e-?\d{0,4})?$")   # (being typed)
# EvKind: what the NDA did with the last event
EV_KEY, EV_NOT_OURS, EV_REFUSED, EV_BTN, EV_MISS, EV_BIT = 1, 2, 3, 4, 5, 6
INT_RE = {10: re.compile(r"^-?(\d{1,3}(,\d{3})+|\d+)$"),
          16: re.compile(r"^[0-9A-F]{1,4}( [0-9A-F]{4})*$|^[0-9A-F]+$"),
          8: re.compile(r"^[0-7]+$")}

FLAGS = ("Entering", "JustOp", "EqDone", "ErrFlag", "RPNOn", "SepOn", "TapeOn", "Second",
         "RadMode", "MemFlag", "HaveX", "Closed", "WasClosed", "PctFlag", "PctPend")


class Calc:
    def __init__(self, disk=DISK, mode=640):
        self.emu = open_calculator(disk, mode=mode)
        self.screen = mode
        self.syms = Syms(find_base(self.emu))
        self.p = CalcProbe(self.emu)
        self.b = Buttons(self.emu, self.syms, self.p)
        self.beeps0 = 0
        self.clicked = set()        # (mode, second, label)
        self.typed = set()          # (mode, char, command?)
        self._static = {}           # key tables in the code, once read
        self.image = None

    def close(self):
        self.emu.close()

    # ---- state --------------------------------------------------------
    def has(self, name):
        return name.upper() in self.syms.by

    def frozen(self):
        """One read of the NDA's memory serves every peek in the block
        (see Emu.frozen): for reading much, not for waiting."""
        return self.emu.frozen(self.syms.base, self.syms.offs[-1])

    def word(self, name):
        return self.emu.peek_word(self.syms.addr(name))

    def set_word(self, name, v):
        self.emu.poke(self.syms.addr(name), bytes([v & 255, v >> 8]))

    @property
    def display(self):
        return self.p.display

    @property
    def expr(self):
        return self.p.expr

    @property
    def mode(self):
        self.settled(quiet=False)
        return self.word("Mode")

    @property
    def beeps(self):
        return self.word("BeepN") if self.has("BeepN") else 0

    @property
    def digits(self):
        """Significant digits the display had room for, the last time it
        was drawn (fewer than the mode's when the number was too wide)."""
        n = self.word("DispN") if self.has("DispN") else 0
        return n or (9 if self.mode == 0 else 16)

    def tape(self):
        """The tape's lines, oldest first."""
        head, count = self.word("TapeHead"), self.word("TapeCount")
        buf = self.syms.addr("TapeBuf")
        out = []
        for i in range(count):
            line = (head - count + i) % 24
            out.append(self.emu.peek(buf + 32 * line, 32).split(b"\0")[0].decode("mac_roman"))
        return out

    def small_line(self):
        """The display's small line as last drawn (the expression; in
        RPN "y: " and the Y register)."""
        return self.emu.peek(self.syms.addr("LastSmall"), 162).split(b"\0")[0].decode("mac_roman")

    # ---- input ---------------------------------------------------------
    def key(self, ch, cmd=False, expect=EV_KEY):
        """Type a key and wait for the NDA to finish with it.  -> what
        it did (EV_KEY: took it; EV_NOT_OURS: left it to the system;
        EV_REFUSED).  It must be `expect` (None: whichever)."""
        self.settled(quiet=False)
        with self.frozen():
            self.typed.add((self.word("Mode"), ch, cmd))
            before = self.p.done
        self.set_word("EvKind", 0)
        # (down and up are a frame apart as it is: no more waiting needed)
        self.emu.type((CMD if cmd else "") + ch, hold=0.005, gap=0)
        self.p.wait_done(before)
        kind = self.word("EvKind")
        if kind not in (EV_KEY, EV_NOT_OURS, EV_REFUSED):
            raise AssertionError(f"key {ch!r}: the event handled was of kind {kind}")
        if expect is not None and kind != expect:
            raise AssertionError(f"key {ch!r}: kind {kind}, expected {expect}")
        return kind

    def keys(self, text):
        for ch in text:
            self.key(ch)

    def click(self, label):
        self.clicked.add((self.mode, self.word("Second"), label))
        for attempt in range(3):
            try:
                self.set_word("EvKind", 0)
                self.b.click(label)
                break
            except EmuError:                      # (the pointer didn't settle)
                if attempt == 2:
                    raise
                time.sleep(0.5)
        if self.word("EvKind") != EV_BTN:
            raise AssertionError(f"click {label!r}: the NDA saw event kind {self.word('EvKind')}")
        return self.word("EvAct")

    def click_bit(self, n, expect=EV_BIT):
        self.settled(quiet=False)
        self.set_word("EvKind", 0)
        self.b.click_bit(n)
        if expect is None:
            return
        if self.word("EvKind") != expect or (expect == EV_BIT and self.word("EvAct") != n):
            raise AssertionError(f"bit {n}: kind {self.word('EvKind')}, bit {self.word('EvAct')}")

    def fn(self, name):
        """Press a function by the name it has on its layer."""
        want2 = name in SECOND
        if bool(self.word("Second")) != want2:
            self.click("2nd")
        self.click(SECOND.get(name, name))

    def pick(self, item):
        self.b.pick("Mode", item)

    def run(self, script, stop_on_error=False):
        """Typed keys; {label} clicks a button; {Mode>Item} picks from the
        Mode pop-up; {bit:n} clicks a bit; {fn:name} presses a function
        on whichever layer has it; {scrap:text} puts text on the
        clipboard (and clears); CMD holds Open-Apple for the next key."""
        held = False
        for click, ch in TOKEN.findall(script):
            if stop_on_error and self.word("ErrFlag"):
                return                            # (the next key would start over)
            if click.startswith("Mode>"):
                self.pick(click[5:])
            elif click.startswith("bit:"):
                self.click_bit(int(click[4:]))
            elif click.startswith("fn:"):
                self.fn(click[3:])
            elif click.startswith("scrap:"):
                self.set_scrap(click[6:])
            elif click:
                self.click(click)
            elif ch == CMD:
                held = True
            else:
                self.key(ch, held)
                held = False

    def clear(self):
        self.keys(ESC + ESC)

    def reset(self, mode="Basic", rpn=False):
        """A known state: `mode`, decimal, degrees, first layer, memory
        clear, separators on, tape off, nothing entered."""
        if self.word("ErrFlag") or self.word("Entering"):
            self.clear()
        sci_work = self.word("Second") or self.word("RadMode") or self.word("MemFlag")
        if sci_work and self.screen == 640:
            if self.mode != 1:
                self.key("2", cmd=True)
            if self.word("Second"):
                self.click("2nd")
            if self.word("RadMode"):
                self.click("Rad")
            if self.word("MemFlag"):
                self.click("mc")
        if self.word("Base") != 10:
            if self.mode != 2:
                self.key("3", cmd=True)
            self.click("DEC")
        if bool(self.word("RPNOn")) != rpn:
            self.key("r", cmd=True)
        if not self.word("SepOn"):
            self.key(",", cmd=True)
        if self.word("TapeOn"):
            self.key("t", cmd=True)
        want = MODES.index(mode)
        if self.mode != want:
            self.key("123"[want], cmd=True)
        self.clear()
        st = {n: self.word(n) for n in ("Mode", "Base", "RPNOn", "SepOn", "TapeOn", "Second",
                                         "RadMode", "MemFlag", "ErrFlag", "Entering", "VSP", "OSP")}
        ok = {"Mode": want, "Base": 10, "RPNOn": int(rpn), "SepOn": 1, "TapeOn": 0, "Second": 0,
              "RadMode": 0, "MemFlag": 0, "ErrFlag": 0, "Entering": 0, "VSP": 0, "OSP": 0}
        if st != ok or self.display != "0":
            raise AssertionError(f"reset left {st}, display {self.display!r}")

    def set_scrap(self, text):
        """Put `text` on the clipboard: copy a number of the same length
        in Programmer octal (up to 22 digits), then write over the
        scrap's bytes through the handle PasteNumber keeps."""
        if isinstance(text, str):
            text = text.encode("mac_roman")
        if not 0 < len(text) <= 22:
            raise ValueError("1..22 characters")
        mode, base = self.mode, self.word("Base")
        if mode != 2:
            self.key("3", cmd=True)
        self.click("OCT")
        self.clear()
        self.keys("1" * len(text))
        self.key("c", cmd=True)
        self.key("v", cmd=True)
        h = self.emu.peek_long(self.syms.addr("ScrapH")) & 0xFFFFFF
        ptr = self.emu.peek_long(h) & 0xFFFFFF
        if self.emu.peek(ptr, len(text)) != b"1" * len(text):
            raise AssertionError("the scrap isn't where ScrapH says")
        self.emu.poke(ptr, text)
        self.clear()
        self.click({16: "HEX", 10: "DEC", 8: "OCT"}[base])
        if mode != 2:
            self.key("123"[mode], cmd=True)
        self.clear()
        self.beeps0 = self.beeps          # (tests count beeps from here)

    # ---- the screen ----------------------------------------------------
    def origin(self):
        return self.b.origin()

    def quiet(self, timeout=5):
        """Wait until a typed key's highlight has been released."""
        t0 = time.monotonic()
        while self.word("Flashing") and time.monotonic() - t0 < timeout:
            time.sleep(0.05)
        time.sleep(0.1)

    def settled(self, timeout=60, quiet=True):
        """Wait until the NDA has no idle work left.  When idle it draws
        the other modes' canvases ahead of time, and while it does, Mode
        and the window-size words are briefly the other mode's: nothing
        that reads them (or the screen) may run across that."""
        if not self.has("PreBusy"):
            return
        if quiet:
            self.quiet()
        a = self.syms.addr("CanValM")
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            with self.frozen():
                m = self.word("Mode")
                v = self.emu.peek(a, 6)
                busy = self.word("PreBusy")
            todo = [i for i in range(3) if i != m and not (v[2 * i] | v[2 * i + 1])
                    and not (self.screen == 320 and i == 1)]
            # (not drawing, and nothing left to draw: so none can begin)
            if not busy and not todo:
                return
            time.sleep(0.05)
        raise AssertionError("idle drawing never finished")

    def grab(self):
        """The window's content, as screen bytes (pointer parked on the
        menu bar, typed-key highlight released)."""
        self.settled()
        self.emu.mouse_to(600 if self.screen == 640 else 300, 4)
        time.sleep(0.15)
        h0, v0 = self.origin()
        f = 1 if self.screen == 640 else 2
        w, h = self.word("WinW"), self.word("WinH")
        return screen_bytes(self.emu, h0 * f, v0, h0 * f + w, v0 + h)

    def display_pixels(self):
        self.settled()
        self.emu.mouse_to(600 if self.screen == 640 else 300, 4)
        time.sleep(0.15)
        h0, v0 = self.origin()
        f = 1 if self.screen == 640 else 2
        return screen_bytes(self.emu, h0 * f + 8, v0 + 13, h0 * f + self.word("BaseW") - 8, v0 + 46)

    def invalidate(self):
        """Forget every canvas: the next redraw is from scratch."""
        self.set_word("CanValid", 0)
        a = self.syms.addr("CanValM")
        self.emu.poke(a, bytes(6))

    def redrawn(self):
        """The window's pixels after a redraw from scratch (the
        separators toggled twice, each a full redraw of a forgotten
        canvas): what `grab` should already be showing."""
        for _ in range(2):
            self.invalidate()
            self.key(",", cmd=True)
        return self.grab()

    def check_screen(self):
        """Incremental drawing == drawing from scratch.  -> None or a
        description of the difference."""
        a = self.grab()
        b = self.redrawn()
        if a == b:
            return None
        w = (self.word("WinPW") + 3) // 4 if self.has("WinPW") else (self.word("WinW") + 3) // 4
        w = len(a) // self.word("WinH") or w
        diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        rows = sorted({i // w for i in diff})
        cols = sorted({i % w for i in diff})
        self.last_diff = (a, b, w)
        return (f"{len(diff)} screen bytes differ from a fresh redraw (rows {rows[0]}..{rows[-1]}, "
                f"byte columns {cols[0]}..{cols[-1]} of {w})")

    def save_diff(self, path):
        """Write the last check_screen difference as a grey PNG: the
        screen as it was, above the same redrawn from scratch."""
        import struct
        import zlib
        a, b, w = self.last_diff
        h = len(a) // w
        rows = bytearray()
        for img in (a, bytes([0x66]) * (4 * w), b):
            for y in range(len(img) // w):
                rows.append(0)
                for byte in img[y * w:(y + 1) * w]:
                    rows += bytes(((byte >> sh) & 3) * 85 for sh in (6, 4, 2, 0))

        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(b"\x89PNG\r\n\x1a\n"
                               + chunk(b"IHDR", struct.pack(">IIBBBBB", w * 4, 2 * h + 4, 8, 0, 0, 0, 0))
                               + chunk(b"IDAT", zlib.compress(bytes(rows))) + chunk(b"IEND", b""))

    # ---- invariants ----------------------------------------------------
    def snapshot(self):
        end = self.syms.base + self.syms.offs[-1]
        self.image = self.emu.peek_ram(self.syms.base, end - self.syms.base)

    def changed_labels(self):
        """Labels whose bytes differ from the snapshot."""
        now = self.emu.peek_ram(self.syms.base, len(self.image))
        out = set()
        for i, (x, y) in enumerate(zip(self.image, now)):
            if x != y:
                out.add(self.syms.name(self.syms.base + i).split("+")[0])
        return out

    def invariants(self):
        """-> a list of what is wrong (empty when all is well)."""
        self.settled(quiet=False)
        with self.frozen():                  # (some sixty reads as one)
            return self._invariants()

    def _invariants(self):
        w = self.word
        bad = []

        def need(cond, what):
            if not cond:
                bad.append(what)
        mode, base = w("Mode"), w("Base")
        need(mode < 3, f"Mode {mode}")
        need(base in (8, 10, 16), f"Base {base}")
        for f in FLAGS:
            need(w(f) in (0, 1), f"{f} = {w(f)}")
        need(w("InEquals") == 0, "InEquals left set")
        need(w("NoSep") == 0, "NoSep left set")
        vsp, osp, ppsp = w("VSP"), w("OSP"), w("PPSP")
        need(vsp % 10 == 0 and vsp <= 240, f"VSP {vsp}")
        need(osp % 2 == 0 and osp <= 48, f"OSP {osp}")
        need(ppsp % 2 == 0 and ppsp <= osp, f"PPSP {ppsp} (OSP {osp})")
        need(w("ExprLen") <= 159, f"ExprLen {w('ExprLen')}")
        need(w("OperLen") <= 159, f"OperLen {w('OperLen')}")
        need(w("EntLen") <= 30, f"EntLen {w('EntLen')}")
        need(w("EntExpLen") <= 4, f"EntExpLen {w('EntExpLen')}")
        need(w("TapeHead") < 24 and w("TapeCount") <= 24, "tape ring")
        if w("RPNOn"):
            need(vsp == 0 and osp == 0, "RPN with pending algebraic stacks")
        d, err = self.display, w("ErrFlag")
        need((d == "Not a number") == bool(err), f"display {d!r} with ErrFlag {err}")
        if not err:
            if mode == 2:
                need(bool(INT_RE[base].match(d)), f"display {d!r} in base {base}")
                need(self.word("XReg") is not None and self.emu.peek_word(self.syms.addr("XReg") + 8) == 0,
                     "Programmer X has a high word")
            else:
                need(bool((ENTRY_RE if w("Entering") else FLOAT_RE).match(d)), f"display {d!r}")
                need(self.emu.peek_word(self.syms.addr("XReg") + 8) & 0x7FFF != 0x7FFF,
                     "X is NaN/infinite without the error state")
        if self.has("DispClip"):
            need(w("DispClip") == 0, f"display {d!r} drawn clipped")
        h0, v0 = self.origin()
        scr = 640 if self.screen == 640 else 320
        need(0 <= h0 and h0 + w("WinPW") <= scr and 0 <= v0 and v0 + w("WinH") <= 200,
             f"window at {h0},{v0} off the screen")
        return bad

    # ---- coverage ------------------------------------------------------
    def _table(self, name):
        if name not in self._static:         # (tables in the code: read once)
            with self.frozen():
                self._static[name] = self._table1(name)
        return self._static[name]

    def _table1(self, name):
        bank = self.syms.base & 0xFF0000
        p = self.syms.addr(name)
        out = []
        while True:
            rec = self.emu.peek(p, 18)
            v = [int.from_bytes(rec[i:i + 2], "little") for i in range(0, 18, 2)]
            if v[0] == 0xFFFF:
                return out
            out.append((self.b._cstr(bank | v[7]), self.b._cstr(bank | v[8]), v[6]))
            p += 18

    def _keys(self, name):
        if name not in self._static:
            with self.frozen():
                self._static[name] = self._keys1(name)
        return self._static[name]

    def _keys1(self, name):
        p = self.syms.addr(name)
        out = []
        while True:
            ch, act, mask = (self.emu.peek_word(p + i) for i in (0, 2, 4))
            if ch == 0:
                return out
            out.append((chr(ch), mask))
            p += 6

    def uncovered(self):
        """Buttons (both layers) and key-table rows this run never used."""
        missing = []
        tables = ("BtnsBasic", "BtnsSci", "BtnsProg") if self.screen == 640 else ("BtnsBasic3", None, "BtnsProg3")
        for m, t in enumerate(tables):
            if t is None:
                continue
            for label, label2, style in self._table(t):
                if label == "Mode":
                    continue                      # (the pop-up: picked, not clicked)
                if label2 == label:
                    hit = (m, 0, label) in self.clicked or (m, 1, label) in self.clicked
                else:
                    hit = (m, 0, label) in self.clicked
                    if (m, 1, label) not in self.clicked:
                        missing.append(f"{MODES[m]}: 2nd-layer {label2}")
                if not hit:
                    missing.append(f"{MODES[m]}: button {label}")
        for name, cmd in (("PlainKeys", False), ("CmdKeys", True)):
            for ch, mask in self._keys(name):
                for m in range(3):
                    if self.screen != 640 and m == 1:
                        continue
                    if mask >> m & 1 and (m, ch, cmd) not in self.typed:
                        missing.append(f"{MODES[m]}: {'Command-' if cmd else 'key '}{ch!r}")
        for m in range(3):
            if self.screen != 640 and m == 1:
                continue
            for ch in "0123456789" + ("abcdefABCDEF" if m == 2 else ""):
                if (m, ch, False) not in self.typed:
                    missing.append(f"{MODES[m]}: key {ch!r}")
        return missing


def keys_for(x, mode=1):
    """The keys that type the number `x` in a float mode: digits, "n"
    for a minus sign, and (Scientific only) "e" for an exponent."""
    from decimal import Decimal
    d = Decimal(str(x))
    if d == 0:
        return "0"
    sign, digs, e = d.normalize().as_tuple()
    raw = "".join(map(str, digs))
    k = len(raw)
    p = k + e                                   # digits before the point
    exp = None
    if e >= 0 and p <= 16:
        body = raw + "0" * e
    elif e < 0 < p:
        body = raw[:p] + "." + raw[p:]
    elif e < 0 and -p < 6:
        body = "0." + "0" * (-p) + raw
    else:
        body = raw[0] + ("." + raw[1:] if k > 1 else "")
        exp = p - 1
    out = body + ("n" if sign else "")
    if exp is not None:
        if mode != 1:
            raise ValueError(f"{x} needs an exponent")
        out += "e" + ("n" if exp < 0 else "") + str(abs(exp))
    return out
