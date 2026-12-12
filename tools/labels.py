#!/usr/bin/env python3
"""labels.py -- name every operand symbol the sources never define.

gsasm assembles an undefined label as 0 without a word, so a misspelt
name becomes a wild store.  Run after editing; it prints nothing when
all is well.  Local labels (@x) are checked within their own scope
(between two ordinary labels).  Toolbox and SANE macro names are not
operands and are not checked.
"""
import re
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
REG = {"a", "x", "y", "s"}


def main():
    defined, uses, bad = set(), [], []
    for f in sorted(SRC.glob("*.aii")):
        scope, local = None, {}
        pend = []
        for n, raw in enumerate(f.read_text(encoding="mac_roman").splitlines(), 1):
            line = raw.split(";")[0] if not raw.lstrip().startswith("*") else ""
            if not line.strip():
                continue
            m = re.match(r"^([A-Za-z_@&][\w]*)", line)
            lab = m.group(1) if m else None
            rest = line[len(lab):] if lab else line
            parts = rest.split(None, 1)
            op = parts[0] if parts else ""
            arg = parts[1] if len(parts) > 1 else ""
            if lab and not lab.startswith("&"):
                if lab.startswith("@"):
                    local.setdefault(scope, set()).add(lab)
                else:
                    defined.add(lab.upper())
                    scope = (f.name, lab, n)
            if op.upper() in ("MACRO", "MEND", "INCLUDE", "PRINT", "MACHINE", "LONGA", "LONGI", "STRING",
                              "CASE", "SEG", "PROC", "ENDP", "END", "EXPORT", "IMPORT", "ENTRY", "TITLE", "IF",
                              "ELSE", "ENDIF", "MSB", "BLANKS", "GBLA", "GBLC", "LCLA", "LCLC", "SETA", "SETC"):
                continue
            arg = re.sub(r"'[^']*'", "", arg)
            if op in ("Sane1", "Sane2"):                 # (the SANE opcode macro)
                arg = arg.split(",", 1)[1] if "," in arg else ""
            for sym in re.findall(r"(?<![\w$%&])([A-Za-z_@][\w]*)", arg):
                if sym.lower() in REG or sym.startswith("&"):
                    continue
                uses.append((f.name, n, scope, sym, op))
        for (fn, n, sc, sym, op) in [u for u in uses if u[0] == f.name]:
            if sym.startswith("@") and sym not in local.get(sc, ()):
                bad.append(f"{fn}:{n}: {sym} is not in this scope")
    for fn, n, sc, sym, op in uses:
        if not sym.startswith("@") and sym.upper() not in defined:
            bad.append(f"{fn}:{n}: {sym} is not defined ({op})")
    seen = set()
    for b in bad:
        key = b.split(": ", 1)[1]
        if key not in seen:
            seen.add(key)
            print(b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
