"""emu.py -- drive GSSquared from test scripts, over its debug protocol.

Needs a GSSquared that has the external debug protocol (`--debug PATH`,
upstream since late 2026) and its MOUSEEVENT command, with a ROM 03 image
at build/resources/roms/apple2gs_rom3/main.rom.  Point GS2_BIN at the
binary (<checkout>/build/GSSquared); the Python client, gs2debug, is
imported from the same checkout's clients/python/src (or $GS2_ROOT's).

The emulator runs headless (SDL's dummy video and audio drivers): no
window, and nothing the host's mouse or keyboard can disturb.  Set
GS2_WINDOW=1 to watch a run in a normal window; then leave the host
mouse off it, since a real mouse moving over it moves the IIgs pointer.
"""
from __future__ import annotations

import contextlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path
from typing import Optional

DEFAULT_GS2_BIN = os.path.expanduser("~/src/gssquared/build/GSSquared")

# Event Manager's cursor position under ROM 03 (x lo, y lo, x hi, y hi).
EM_MOUSE = 0xE10190

# SDL3 scancodes and modifier bits (see gs2debug.keys).
SC_LSHIFT, SC_LALT, SC_LGUI = 225, 226, 227
SC_ESCAPE, SC_BACKSPACE = 41, 42
KMOD_LSHIFT, KMOD_LALT, KMOD_LGUI = 0x0001, 0x0100, 0x0400

# The host key GSSquared reads as Open-Apple: Command unless the user's
# Apple Keys setting says otherwise (then set GS2_OPEN_APPLE=alt or
# =command).
# (GSSquared's own default is Command on a Mac and Alt elsewhere.)
_APPLE = os.environ.get("GS2_OPEN_APPLE") or ("command" if sys.platform == "darwin" else "alt")
OPEN_APPLE = (SC_LALT, KMOD_LALT) if _APPLE == "alt" else (SC_LGUI, KMOD_LGUI)
CMD_PREFIX = "\x11"      # in type(): hold Open-Apple for the next key


class EmuError(RuntimeError):
    pass


def _import_gs2debug(binary: Path):
    root = Path(os.environ.get("GS2_ROOT") or binary.resolve().parent.parent)
    src = root / "clients" / "python" / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    try:
        import gs2debug
    except ImportError as e:
        raise EmuError(f"gs2debug not found under {src} (set GS2_ROOT)") from e
    if not hasattr(gs2debug.Client, "mouse_event"):
        raise EmuError("this GSSquared's debug protocol has no MOUSEEVENT")
    return gs2debug


class Emu:
    """A running GSSquared plus a debug-protocol client."""

    def __init__(self, disk: Optional[str] = None, gs2_bin: Optional[str] = None,
                 extra_args: Optional[list] = None):
        binary = Path(gs2_bin or os.environ.get("GS2_BIN") or DEFAULT_GS2_BIN)
        if not binary.exists():
            raise EmuError(f"GSSquared not found at {binary} (set GS2_BIN)")
        self.g = _import_gs2debug(binary)
        # A throwaway machine config: GSSquared writes the IIgs battery RAM
        # back into it on quit, so it must not be one of the user's.
        self.tmp = Path(tempfile.mkdtemp(prefix="gs2-"))
        self.sock_path = str(self.tmp / "debug.sock")
        self.log_path = str(self.tmp / "gs2.log")
        cfg = self.tmp / "calc.gs2"
        lines = ['gs2_version = 1', 'name = "Calculator tests"',
                 'platform = "apple2gs_rom3"']
        if os.environ.get("GS2_SPEED"):
            lines.append(f'speed = "{os.environ["GS2_SPEED"]}"')
        lines += ['', '[[cards]]', 'slot = 7', 'card = "pdblock3"']
        if disk:
            lines += ['', '[[storage]]', 'slot = 7', 'drive = 1',
                      f'image = "{Path(disk).resolve()}"']
        cfg.write_text("\n".join(lines) + "\n")
        args = [str(binary), str(cfg), "--debug", self.sock_path, "--no-quit-confirm"]
        args += extra_args or []
        self._log = open(self.log_path, "w")
        env = dict(os.environ)
        if env.get("GS2_WINDOW") != "1":
            env.setdefault("SDL_VIDEODRIVER", "dummy")
            env.setdefault("SDL_AUDIODRIVER", "dummy")
        self.proc = subprocess.Popen(args, cwd=str(binary.parent), env=env,
                                     stdout=self._log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 60
        while not Path(self.sock_path).exists():
            if self.proc.poll() is not None:
                raise EmuError(f"GSSquared exited early; log {self.log_path}")
            if time.monotonic() > deadline:
                self.close()
                raise EmuError("debug socket never appeared")
            time.sleep(0.1)
        self.c = self.g.Client()
        self.c.connect(self.sock_path)
        self.c.hello()
        self._fit = None          # window <- screen mapping, once measured
        self._frozen = None
        self._win = (0.0, 0.0)    # last window position sent

    # -- lifecycle --------------------------------------------------------
    def close(self):
        try:
            if hasattr(self, "c"):
                try:
                    self.c.quit()
                except Exception:
                    pass
                self.c.close()
        finally:
            if self.proc.poll() is None:
                try:
                    self.proc.wait(10)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            self._log.close()
            if os.environ.get("GS2_KEEP_LOG") != "1":
                shutil.rmtree(self.tmp, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # -- memory -----------------------------------------------------------
    # Every request to the emulator is answered at its next frame: 17 ms
    # each, however small and whatever the emulated speed.  So what costs
    # time is the number of reads, and reading the same region many times
    # is done by freezing it: one read, then peeks inside it are served
    # from that copy until the block ends.
    def peek(self, addr: int, n: int = 1) -> bytes:
        f = self._frozen
        if f and f[0] <= addr and addr + n <= f[0] + len(f[1]):
            return f[1][addr - f[0]:addr - f[0] + n]
        return self.c.read_mem(self.g.MEM_MAIN, addr, n)

    @contextlib.contextmanager
    def frozen(self, addr: int, n: int):
        """Within the block, peeks inside [addr, addr+n) see one copy of
        it, read now.  Nothing that waits for memory to change may run
        inside (it never would)."""
        if self._frozen:                    # (already inside one)
            yield
            return
        self._frozen = (addr, self.c.read_mem(self.g.MEM_MAIN, addr, n))
        try:
            yield
        finally:
            self._frozen = None

    def poke(self, addr: int, data: bytes):
        self.c.write_mem(self.g.MEM_MAIN, addr, bytes(data))

    # Reads go through the CPU's view of memory, so in banks $00/$01/$E0/$E1
    # the $C000-$CFFF page hits soft switches: reading $C0E8 then $C0E9 turns
    # the disk motor off and on again, and ROM03's SELIWM then waits
    # forever for it to stop.  Bulk scans must go through peek_ram.
    IO_BANKS = (0x00, 0x01, 0xE0, 0xE1)

    def peek_ram(self, addr: int, n: int) -> bytes:
        """peek() that returns zeros for the I/O page instead of touching it."""
        out = bytearray()
        while n > 0:
            bank, off = addr >> 16, addr & 0xFFFF
            io = bank in self.IO_BANKS
            if io and 0xC000 <= off < 0xD000:
                k = min(n, 0xD000 - off)
                out += bytes(k)
            else:
                end = 0xC000 if io and off < 0xC000 else 0x10000
                k = min(n, 0x10000, end - off)
                out += self.peek(addr, k)
            addr += k
            n -= k
        return bytes(out)

    def peek_word(self, addr: int) -> int:
        b = self.peek(addr, 2)
        return b[0] | (b[1] << 8)

    def peek_long(self, addr: int) -> int:
        return int.from_bytes(self.peek(addr, 4), "little")

    def regs(self) -> dict:
        r = self.c.get_regs()
        cycle, = struct.unpack_from("<Q", r, 0)
        p, db, pb = r[13], r[14], r[15]
        pc, a, x, y, sp, d = struct.unpack_from("<6H", r, 16)
        return {"cycle": cycle, "p": p, "db": db, "pb": pb, "pc": pc,
                "full_pc": (pb << 16) | pc, "a": a, "x": x, "y": y, "sp": sp, "d": d}

    # -- run control ------------------------------------------------------
    def pause(self):
        self.c.pause()

    def resume(self):
        self.c.continue_()

    def _stopped(self, want, timeout):
        """Next stop of kind `want`, skipping any stale ones queued earlier
        (a pause() leaves a STOP_PAUSE event behind)."""
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError("emulator never stopped")
            ev = self.c.wait_stopped(timeout=left)
            if ev.reason == want:
                return ev

    def step(self) -> dict:
        """One instruction (the machine must be paused); returns regs."""
        self.c.step_into(1)
        self._stopped(self.g.STOP_STEP, 10)
        return self.regs()

    def until_pc(self, addr: int, timeout: float = 30) -> dict:
        """Run until the CPU is about to execute `addr` and leave it paused
        there.  Returns regs, plus `cycles`: CPU cycles taken getting there."""
        start = self.regs()["cycle"]
        bp = self.c.bp_set(kind=self.g.BP_KIND_EXEC, address=addr,
                           flags=self.g.BP_FLAG_ENABLED)
        try:
            if self.c.get_status().execution_mode != 0:
                self.c.continue_()
            self._stopped(self.g.STOP_BP_EXEC, timeout)
        finally:
            self.c.bp_clear(bp)
        r = self.regs()
        r["cycles"] = r["cycle"] - start
        return r

    # -- screen -----------------------------------------------------------
    def screenshot(self, path: str) -> str:
        """The SHR screen as a 640x200 PNG, drawn from video memory."""
        path = Path(path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        mem = self.peek(0xE12000, 0x8000)
        pix, scbs, pal = mem[:32000], mem[0x7D00:0x7DC8], mem[0x7E00:0x8000]
        colours = [bytes(((w >> 8 & 15) * 17, (w >> 4 & 15) * 17, (w & 15) * 17))
                   for w in struct.unpack("<256H", pal)]
        rows = bytearray()
        for y in range(200):
            scb = scbs[y]
            pc = colours[(scb & 15) * 16:(scb & 15) * 16 + 16]
            line = pix[y * 160:(y + 1) * 160]
            rows.append(0)
            if scb & 0x80:      # 640 mode: four pixels a byte, dithered palette
                for b in line:
                    rows += (pc[8 + (b >> 6)] + pc[12 + (b >> 4 & 3)]
                             + pc[b >> 2 & 3] + pc[4 + (b & 3)])
            else:               # 320 mode: two pixels a byte, each doubled
                for b in line:
                    rows += pc[b >> 4] * 2 + pc[b & 15] * 2

        def chunk(kind, data):
            return (struct.pack(">I", len(data)) + kind + data
                    + struct.pack(">I", zlib.crc32(kind + data)))
        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", 640, 200, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))
        path.write_bytes(png)
        return str(path)

    def desktop_up(self) -> bool:
        """SHR on, and scanline 0 uniform (a QuickDraw menu bar)."""
        nv = self.peek(0xE0C029)[0]
        if (nv & 0xC0) != 0xC0:
            return False
        return len(set(self.peek(0xE12000, 160))) == 1

    def wait_desktop(self, timeout: float = 180, settle: float = 6) -> float:
        t0 = time.monotonic()
        hits = 0
        while time.monotonic() - t0 < timeout:
            hits = hits + 1 if self.desktop_up() else 0
            if hits >= 2:
                time.sleep(settle)
                return time.monotonic() - t0
            time.sleep(2)
        raise EmuError("desktop never came up")

    # -- mouse ------------------------------------------------------------
    # MOUSEEVENT takes window coordinates, as a real mouse does; GSSquared
    # then walks the IIgs pointer to the matching screen point a step per
    # frame.  We fit window <- screen from two moves, then aim and check.
    def pointer(self) -> tuple:
        b = self.peek(EM_MOUSE, 4)
        return b[0] | b[2] << 8, b[1] | b[3] << 8

    def _settle_pointer(self, want=None, quiet=0.4, timeout=5.0):
        """Wait for the pointer to reach `want` (within a pixel), or to sit
        still for `quiet` seconds: a busy guest can stall it for a while
        mid-move, so a short pause is not an arrival."""
        last, still, t0 = None, time.monotonic(), time.monotonic()
        while True:
            time.sleep(0.03)
            cur = self.pointer()
            now = time.monotonic()
            if want and abs(cur[0] - want[0]) <= 1 and abs(cur[1] - want[1]) <= 1:
                return cur
            if cur != last:
                last, still = cur, now
            elif now - still >= quiet or now - t0 >= timeout:
                return cur

    def _move_window(self, wx, wy, want=None):
        self._win = (wx, wy)
        self.c.mouse_move(wx, wy)
        return self._settle_pointer(want)

    def _calibrate(self):
        (w0x, w0y), (w1x, w1y) = (200.0, 150.0), (400.0, 300.0)
        s0x, s0y = self._move_window(w0x, w0y)
        s1x, s1y = self._move_window(w1x, w1y)
        if s1x == s0x or s1y == s0y:
            raise EmuError("the IIgs pointer doesn't follow MOUSEEVENT "
                           "(is the Event Manager running, and SHR on?)")
        kx, ky = (w1x - w0x) / (s1x - s0x), (w1y - w0y) / (s1y - s0y)
        self._fit = (kx, w0x - kx * s0x, ky, w0y - ky * s0y)

    def mouse_to(self, x: int, y: int, tries: int = 4):
        """Put the pointer within a pixel of (x, y): GSSquared stops
        walking it once it is that close (its sync's deadband), so aim at
        the middle of anything clicked."""
        if self._fit is None:
            self._calibrate()
        kx, bx, ky, by = self._fit
        wx, wy = kx * (x + 0.5) + bx, ky * (y + 0.5) + by
        for _ in range(tries):
            px, py = self._move_window(wx, wy, want=(x, y))
            if abs(px - x) <= 1 and abs(py - y) <= 1:
                return
            wx += kx * (x - px)      # stopped short and stayed there: re-aim
            wy += ky * (y - py)
        raise EmuError(f"pointer stuck at {(px, py)}, wanted {(x, y)}")

    def mouse_button(self, down: bool):
        if down:
            self.c.mouse_down(*self._win)
        else:
            self.c.mouse_up(*self._win)

    def click(self, x: int, y: int, hold: float = 0.15, settle: float = 0.4):
        self.mouse_to(x, y)
        time.sleep(0.2)
        self.mouse_button(True)
        time.sleep(hold)
        self.mouse_button(False)
        time.sleep(settle)

    def drag_menu(self, menu_xy, item_xy, settle: float = 1.0):
        """Press on a menu title, drag to an item, release."""
        self.mouse_to(*menu_xy)
        time.sleep(0.3)
        self.mouse_button(True)
        time.sleep(0.6)
        x0, y0 = menu_xy
        x1, y1 = item_xy
        for i in range(1, 7):
            self.mouse_to(x0 + (x1 - x0) * i // 6, y0 + (y1 - y0) * i // 6)
            time.sleep(0.08)
        time.sleep(0.4)
        self.mouse_button(False)
        time.sleep(settle)

    # -- keyboard ---------------------------------------------------------
    def _key(self, ch: str):
        if ch == "\x1b":
            return SC_ESCAPE, False
        if ch in "\b\x7f":
            return SC_BACKSPACE, False
        try:
            return self.g.keys.ascii_to_key(ch)
        except (KeyError, ValueError) as e:
            raise ValueError(f"cannot type {ch!r}") from e

    def type(self, text: str, hold: float = 0.03, gap: float = 0.03):
        """Type `text` as key presses.  CMD_PREFIX ('\\x11') holds
        Open-Apple down for the key after it."""
        cmd = False
        for ch in text:
            if ch == CMD_PREFIX:
                cmd = True
                continue
            sc, shift = self._key(ch)
            mods = []
            if shift:
                mods.append((SC_LSHIFT, KMOD_LSHIFT))
            if cmd:
                mods.append(OPEN_APPLE)
            m = 0
            for msc, bit in mods:
                m |= bit
                self.c.key_down(msc, m)
            self.c.key_down(sc, m)
            time.sleep(hold)
            self.c.key_up(sc, m)
            for msc, bit in reversed(mods):
                m &= ~bit
                self.c.key_up(msc, m)
            cmd = False
            time.sleep(gap)
