"""Symbol names for emulated addresses (build/calc.map, written by
build.py), and a single-step tracer that uses them."""
import bisect
from pathlib import Path

MAP = Path(__file__).resolve().parent.parent / "build" / "calc.map"


class Syms:
    def __init__(self, base):
        rows = [l.split() for l in open(MAP)]
        self.offs = [int(a, 16) for a, _ in rows]
        self.names = [n for _, n in rows]
        self.by = {n: o for o, n in zip(self.offs, self.names)}
        self.base = base

    def addr(self, name):
        return self.base + self.by[name.upper()]

    def name(self, pc):
        o = pc - self.base
        if o < 0 or o > self.offs[-1] + 0x4000:
            return None
        i = bisect.bisect_right(self.offs, o) - 1
        return f"{self.names[i]}+{o - self.offs[i]:X}" if i >= 0 else None


def find_base(emu, bank_range=range(0, 0x20)):
    """Locate DAAction's prologue+DP check to recover the load base."""
    sig = bytes([0x8B, 0x4B, 0xAB, 0x0B, 0x48, 0xAD])
    s = Syms(0)
    off = s.by["DAACTION"]
    for bank in bank_range:
        i = emu.peek_ram(bank << 16, 0x10000).find(sig)
        if i >= 0:
            return (bank << 16) + i - off
    return None


def trace(emu, syms, start, max_steps=200000, stop=None, tail=60):
    emu.until_pc(start)
    seq, last, outside, trail = [], None, 0, []
    for i in range(max_steps):
        r = emu.step()
        pc = r["full_pc"]
        trail.append(pc)
        trail = trail[-tail:]
        nm = syms.name(pc)
        if nm:
            rt = nm.split("+")[0]
            if rt != last:
                if outside:
                    seq.append(f"<{outside}>")
                seq.append(rt)
                last, outside = rt, 0
        else:
            outside += 1
        if stop and stop(pc, emu):
            break
        if emu.peek(pc, 1)[0] == 0x00:
            seq.append(f"BRK@{pc:06X}")
            break
    return seq, trail
