"""disk.py -- build bootable System 6.0.1 ProDOS hard-disk images (.po)
with the calculator NDA installed in System/Desk.Accs: build_boot_hd.
(The console test target's disk, a system cut down to what a test
program needs, is gstest's to build: gstest.images.build_system_image.)

The whole "Disk 2 of 7 System Disk" tree (both forks, types, dates) is
copied into a fresh 32 MB volume with a2til, then the golden disk's ProDOS
boot blocks are written over blocks 0-1 (a2til lays down a data volume).
The Finder stays as System/Start, so the NDA is reached the way a user
reaches it: Apple menu -> Calculator.  Unless fonts=False, the fonts from
the SystemTools1 and Fonts disks are added to System/Fonts, as a full
install has them.
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path
from typing import Iterable, Optional, Tuple


_ROOT = Path(__file__).resolve().parent.parent


def _find(env: str, name: str) -> str:
    for p in (os.environ.get(env), str(_ROOT.parent / name), os.path.expanduser(f"~/src/{name}")):
        if p and os.path.isdir(os.path.join(p, name)):
            return p
    sys.exit(f"{name} not found: pip install {name}, or set {env} to a checkout "
             "(python3 build.py --check lists what is needed)")


# a2til writes the ProDOS image: a checkout named by $A2TIL_PATH, else
# the installed package (pip install a2til), else a checkout beside
# this one or in ~/src.
if os.environ.get("A2TIL_PATH"):
    sys.path.insert(0, _find("A2TIL_PATH", "a2til"))
try:
    from a2til import prodos  # noqa: E402
except ImportError:
    sys.path.insert(0, _find("A2TIL_PATH", "a2til"))
    from a2til import prodos  # noqa: E402

# Apple's System 6.0.1 disk images (.2mg): $SYS601_DISKS, else the copy
# under gsasm's ref/.
def _disks() -> Path:
    if os.environ.get("SYS601_DISKS"):
        return Path(os.environ["SYS601_DISKS"])
    for p in (os.environ.get("GSASM_PATH"), str(_ROOT.parent / "gsasm"), os.path.expanduser("~/src/gsasm")):
        if p and (Path(p) / "ref" / "GSOS_6" / "System601_disks").is_dir():
            return Path(p) / "ref" / "GSOS_6" / "System601_disks" / "System 6.0.1"
    return Path("System 6.0.1")                  # (reported missing, by name, when used)


DISKS = _disks()
GOLDEN = DISKS / "Disk 2 of 7 System Disk.2mg"
# A full install also has every font from SystemTools1 and the Fonts disk
# (Helvetica 9-96 among them); most IIgs systems in use today do.
FONT_DISKS = [DISKS / "Disk 3 of 7 SystemTools1.2mg", DISKS / "Disk 5 of 7 Fonts.2mg"]

FT_NDA = 0xB8


def _boot_blocks(path: Path) -> bytes:
    missing = [str(d) for d in [GOLDEN] + FONT_DISKS if not d.exists()]
    if missing:
        sys.exit("System 6.0.1 disk images not found (set SYS601_DISKS):\n  " + "\n  ".join(missing))
    with open(path, "rb") as f:
        head = f.read(64)
        off = struct.unpack("<I", head[24:28])[0] if head[:4] == b"2IMG" else 0
        f.seek(off)
        return f.read(1024)


def _copy_tree(src, dst, sdir: str, ddir: str, rel: str = "") -> int:
    n = 0
    for e in src.scandir(sdir):
        sp, dp = f"{sdir}/{e.name}", f"{ddir}/{e.name}"
        if e.is_dir():
            dst.mkdir(dp)
            n += _copy_tree(src, dst, sp, dp, f"{rel}{e.name}/")
            continue
        ent = e.stat()
        data = src.read_file(sp, fork="data")
        rsrc = src.read_file(sp, fork="rsrc") if e.is_extended() else None
        dst.write_file(dp, data, file_type=e.type, aux_type=e.aux_type, resource=rsrc)
        dst.set_file_info(dp, access=e.access, creation=ent.creation,
                          last_mod=ent.last_mod)
        n += 1
    return n


def build_boot_hd(out_path: str, nda: Optional[Tuple[bytes, Optional[bytes]]] = None,
                  nda_name: str = "Calculator",
                  extra: Iterable[Tuple[str, bytes, Optional[bytes], int, int]] = (),
                  blocks: int = 65535, volname: str = "CALCHD",
                  fonts: bool = True) -> str:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    boot = _boot_blocks(GOLDEN)
    prodos.create(str(out), volname, blocks=blocks)
    src = prodos.Volume(str(GOLDEN), readonly=True)
    dst = prodos.Volume(str(out))
    _copy_tree(src, dst, f"/{src.name}", f"/{dst.name}")
    if fonts:
        for disk in FONT_DISKS:
            fsrc = prodos.Volume(str(disk), readonly=True)
            fdir = f"/{fsrc.name}/System/Fonts"
            for e in fsrc.scandir(fdir):
                if e.is_dir() or e.type != 0xC8:
                    continue
                dst.write_file(f"/{dst.name}/System/Fonts/{e.name}",
                               fsrc.read_file(f"{fdir}/{e.name}", fork="data"),
                               file_type=e.type, aux_type=e.aux_type, overwrite=True)
            fsrc.close()
    if nda is not None:
        data, rsrc = nda
        dst.write_file(f"/{dst.name}/System/Desk.Accs/{nda_name}", data,
                       file_type=FT_NDA, aux_type=0, resource=rsrc)
    for rel, data, rsrc, ft, at in extra:
        dst.write_file(f"/{dst.name}/{rel}", data, file_type=ft, aux_type=at,
                       resource=rsrc, overwrite=True)
    dst.flush()
    dst.close()
    src.close()
    with open(out, "r+b") as f:
        f.write(boot)
    return str(out)


if __name__ == "__main__":
    print(build_boot_hd(sys.argv[1] if len(sys.argv) > 1 else "build/boot.po"))
