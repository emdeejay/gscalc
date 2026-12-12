#!/usr/bin/env python3
"""symmap.py -- the Calculator's labels with their offsets in the load
segment (the Calc PROC follows the NDAHeader PROC), sorted by address.

    python3 tools/symmap.py [base]      # print them, offset by a hex base

build.py writes the same list to build/calc.map, which the test harness
uses to turn names into addresses in emulated memory.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from build import find_gsasm, find_includes  # noqa: E402


def symbols():
    """[(offset, NAME)] for every label in the Calc segment, by offset."""
    gs = find_gsasm()
    if isinstance(gs, Path) and str(gs) not in sys.path:
        sys.path.insert(0, str(gs))
    from gsasm import asm
    asm_inc, rez_inc = find_includes()
    a = asm.assemble(str(HERE / "src" / "calc.aii"),
                     [str(HERE / "src"), str(asm_inc), str(rez_inc)])
    # segs: [pre-PROC, NDAHeader, Calc]; the linker lays them end to end
    segnum = {s.name.upper(): i for i, s in enumerate(a.segs) if s.name}
    calc = segnum["CALC"]
    hdr_len = a.segs[segnum["NDAHEADER"]].length()
    return sorted((v + hdr_len, name) for name, v in a.symbols.items()
                  if a.symseg.get(name) == calc)


def main():
    base = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0
    for off, name in symbols():
        print(f"{off + base:06X} {name}")


if __name__ == "__main__":
    main()
