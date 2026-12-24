#!/usr/bin/env python3
"""applecalc.py -- drive Apple's own Calculator desk accessory (System
6.0.1, SystemTools1:System/Desk.Accs/Calculator) in the emulator, to
see what it does with the keys ours is given.

    python3 tools/applecalc.py "2+3*4=" "1/0="      # each from clear
    python3 tools/applecalc.py --shot out.png "1/3="

Apple's file is not in this repository: it is read from your System
6.0.1 disk images ($SYS601_DISKS, as build.py --disk) into a throwaway
disk, build/applecalc.po, in place of ours.

Reading its display.  The accessory keeps what it shows as a Pascal
string in its own data.  `AppleCalc` finds it once a session: it types
a number unlikely to be in memory by chance, searches RAM for it, and
keeps the address whose string follows the next keys typed and then a
result.  A
screenshot (--shot) is how that reading was checked against the pixels.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DISK = ROOT / "build" / "applecalc.po"
SRC_DISK = "Disk 3 of 7 SystemTools1.2mg"
MARK = "918273"
CLR = (90, 83)                  # the Clr button, on the screen, as the window opens


def build_disk(out=DISK):
    from harness import disk
    v = disk.prodos.Volume(str(disk._disks() / SRC_DISK), readonly=True)
    data = v.read_file(f"/{v.name}/System/Desk.Accs/Calculator", fork="data")
    v.close()
    return disk.build_boot_hd(str(out), nda=(data, None))


class AppleCalc:
    def __init__(self, image=DISK, settle=0.35):
        from harness.calc import open_calculator
        if not Path(image).exists():
            build_disk(image)
        self.settle = settle
        self.emu = open_calculator(str(image))
        try:
            self.addr = self._locate()
        except Exception:
            self.emu.close()
            raise

    def close(self):
        self.emu.close()

    def _locate(self):
        emu = self.emu
        emu.keyboard.type(MARK)
        emu.wait(1)
        found = []
        for bank in range(0x00, 0x20):
            mem = emu.memory.read_ram(bank << 16, 0x10000)
            found += [(bank << 16) | m.start() for m in re.finditer(bytes([len(MARK)]) + MARK.encode(), mem)]
        emu.keyboard.type("5")
        emu.wait(1)
        want = bytes([len(MARK) + 1]) + (MARK + "5").encode()
        live = [a for a in found if emu.memory.read(a, len(want)) == want]
        # (what is typed is kept in a second string, which a result
        # doesn't touch: the display's is the one "=" rewrites)
        emu.keyboard.type("+1=")
        emu.wait(1)
        live = [a for a in live if emu.memory.read(a, len(want)) != want
                and b"9182736" in emu.memory.read(a, 20)]
        if len(live) != 1:
            raise RuntimeError(f"display string not pinned down: {[hex(a) for a in found]} -> "
                               f"{[hex(a) for a in live]}")
        return live[0]

    @property
    def display(self) -> str:
        b = self.emu.memory.read(self.addr, 40)
        return b[1:1 + b[0]].decode("mac_roman")

    def raw(self, n=40) -> bytes:
        return self.emu.memory.read(self.addr, n)

    def clear(self):
        self.emu.mouse.click(*CLR)
        self.emu.wait(self.settle)

    def type(self, keys: str) -> str:
        self.emu.keyboard.type(keys)
        self.emu.wait(self.settle)
        return self.display

    def run(self, keys: str) -> str:
        """From clear: type `keys` -> the display."""
        self.clear()
        return self.type(keys)

    def steps(self, keys: str) -> list:
        """From clear: the display after each key."""
        self.clear()
        return [self.type(k) for k in keys]


def main():
    args = sys.argv[1:]
    shot = None
    if "--shot" in args:
        i = args.index("--shot")
        shot = args[i + 1]
        del args[i:i + 2]
    a = AppleCalc()
    try:
        for keys in args:
            print(f"{keys!r} -> {a.run(keys)!r}", flush=True)
        if shot:
            a.emu.screenshot(shot)
    finally:
        a.close()


if __name__ == "__main__":
    main()
