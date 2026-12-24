#!/usr/bin/env python3
"""symmap.py -- the Calculator's labels with their offsets in the load
segment (the Calc PROC follows the NDAHeader PROC), sorted by address.

    python3 tools/symmap.py [base]      # print them, offset by a hex base

build.py writes the same list to build/calc.map, which the test harness
uses to turn names into addresses in emulated memory.  (The console
test target's map, and the checks for labels defined twice or not at
all, are gstest's: gstest.guestbuild.)
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from build import find_gsasm, find_includes  # noqa: E402


def _assemble(src, extra=()):
    gs = find_gsasm()
    if isinstance(gs, Path) and str(gs) not in sys.path:
        sys.path.insert(0, str(gs))
    from gsasm import asm
    asm_inc, rez_inc = find_includes()
    return asm.assemble(str(HERE / src), [str(HERE / d) for d in ("src",) + tuple(extra)]
                        + [str(asm_inc), str(rez_inc)])


def symbols(src="src/calc.aii", seg="CALC", extra=()):
    """[(offset, NAME)] for every label in segment `seg` of `src`, by
    offset in the load segment (the linker lays the source's segments
    end to end: the Calculator's are NDAHeader, then Calc)."""
    a = _assemble(src, extra)
    segnum = {s.name.upper(): i for i, s in enumerate(a.segs) if s.name}
    n = segnum[seg]
    before = sum(s.length() for s in a.segs[:n])
    return sorted((v + before, name) for name, v in a.symbols.items()
                  if a.symseg.get(name) == n)


def main():
    base = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0
    for off, name in symbols():
        print(f"{off + base:06X} {name}")


if __name__ == "__main__":
    main()
