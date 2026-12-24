#!/usr/bin/env python3
"""build.py -- run the project makefile with gsmake (the gsasm toolchain's
MPW makefile runner), then optionally package a bootable test disk.

    python3 build.py              # gsmake -> build/Calculator(.rsrc),
                                  #    and build/calc.map (labels, for tests)
    python3 build.py -D TEST=1    # pass assembler defines through gsmake
    python3 build.py --disk       # ...and build/calc.po (System 6.0.1 HD
                                  #    with the NDA in System/Desk.Accs and
                                  #    a full install's fonts)
    python3 build.py --disk --no-fonts   # ...the boot disk's fonts only
    python3 build.py --check      # what is needed, and what is missing
    python3 build.py --release    # ...and build/release/Calc.<version>
                                  #    .shk (ShrinkIt) and .po (800K ProDOS
                                  #    disk): the NDA and a ReadMe, nothing
                                  #    of Apple's
    python3 build.py --console    # ...and build/CalcTest, the console test
                                  #    target (test/), with build/calctest.map
                                  #    and build/calctest.po: a minimal
                                  #    System 6.0.1 disk that boots into it
                                  #    (needs gstest: requirements-test.txt)
    python3 build.py --disk320    # ...and build/calc320.po: the same disk
                                  #    with Host320 (tests/host320), a
                                  #    320-mode desktop, as System/Start;
                                  #    build/calc320nofm.po also has
                                  #    NoFontMgr (no Font Manager)

The build itself is entirely gsasm: AsmIIgs, LinkIIgs and RezIIgs recipes
in ./makefile, executed in-process by gsmake.  Python here only locates
gsasm and (for --disk) drives a2til to write the disk image.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


NEEDED_INCLUDES = ("M16.Locator", "M16.Memory", "M16.QuickDraw", "M16.Font", "M16.Event",
                   "M16.Window", "M16.Menu", "M16.Desk", "M16.Scrap", "M16.MiscTool",
                   "E16.SANE", "M16.SANE")


GSASM_HOW = ("pip install 'gsasm>=0.7', or set GSASM_PATH to a checkout of "
             "https://github.com/emdeejay/gsasm")


def find_gsasm(fatal: bool = True):
    """A gsasm checkout ($GSASM_PATH, ../gsasm, ~/src/gsasm), else the
    installed package, if it has gsmake -> its directory, or True."""
    for p in (os.environ.get("GSASM_PATH"), str(HERE.parent / "gsasm"),
              os.path.expanduser("~/src/gsasm")):
        if p and os.path.isdir(os.path.join(p, "gsasm")):
            return Path(p)
    import importlib.util
    old = ""
    if importlib.util.find_spec("gsasm"):
        if importlib.util.find_spec("gsasm.mpwmake"):
            return True
        old = "the installed gsasm has no gsmake (0.6.0 and earlier don't) -- "
    if fatal:
        sys.exit(f"build.py: {old or 'gsasm not found -- '}{GSASM_HOW}")
    return None


def gstest_status():
    """-> (the gstest package's version, "") if it is installed and is
    one this project can use, else (None, what is wrong and what to
    do).  The rules are harness/gstestdep.py's."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    from harness.gstestdep import need_gstest, GstestProblem
    try:
        return need_gstest().__version__, ""
    except GstestProblem as e:
        return None, str(e)


def find_gstest(fatal: bool = True):
    """The gstest package's version, or None (or, if fatal, exit saying
    why not)."""
    version, why = gstest_status()
    if version is None and fatal:
        sys.exit(f"build.py: {why}")
    return version


def find_includes(fatal: bool = True):
    """Apple's IIgs assembler interfaces (AIIGSIncludes, from MPW IIGS or
    APW: M16.* macros, E16.* equates) and Rez types (TypesIIGS.r).  They
    are Apple's, so no repository carries them: $AIIGS_INCLUDES, else
    the copy a gsasm working tree keeps in work/rincludes."""
    gs = find_gsasm(fatal=False)
    roots = [os.environ.get("AIIGS_INCLUDES"),
             str(gs / "work" / "rincludes") if isinstance(gs, Path) else None]
    for r in roots:
        if not r:
            continue
        r = Path(r)
        asm = r / "AIIGSIncludes" if (r / "AIIGSIncludes").is_dir() else r
        if all((asm / n).exists() for n in NEEDED_INCLUDES):
            rez = [d for d in (r, asm, r.parent) if (d / "TypesIIGS.r").exists()]
            if rez:
                return asm, rez[0]
    if fatal:
        sys.exit("build.py: Apple's IIgs interfaces not found -- set AIIGS_INCLUDES to a folder "
                 "holding AIIGSIncludes/ (M16.*, E16.SANE) and TypesIIGS.r (see README, Building)")
    return None


def check() -> int:
    """Say what is and isn't in place to build, make disks and test."""
    rows = []

    def row(what, ok, detail, needed_for):
        rows.append((what, ok, detail, needed_for))
    gs = find_gsasm(fatal=False)
    row("gsasm (with gsmake)", bool(gs), ("installed package" if gs is True else gs) or GSASM_HOW, "build")
    inc = find_includes(fatal=False)
    row("Apple IIgs interfaces", bool(inc), inc[0] if inc else "set AIIGS_INCLUDES", "build")
    import importlib.util
    a2 = next((p for p in (os.environ.get("A2TIL_PATH"), str(HERE.parent / "a2til"),
                           os.path.expanduser("~/src/a2til"))
               if p and os.path.isdir(os.path.join(p, "a2til"))), None)
    if not a2 and importlib.util.find_spec("a2til"):
        a2 = "installed package"
    row("a2til", bool(a2), a2 or "pip install a2til, or set A2TIL_PATH (https://github.com/emdeejay/a2til)",
        "--disk")
    disks = Path(os.environ.get("SYS601_DISKS") or
                 (gs / "ref" / "GSOS_6" / "System601_disks" / "System 6.0.1"
                  if isinstance(gs, Path) else "System 6.0.1"))
    names = ("Disk 2 of 7 System Disk.2mg", "Disk 3 of 7 SystemTools1.2mg", "Disk 5 of 7 Fonts.2mg")
    have = all((disks / n).exists() for n in names)
    row("System 6.0.1 disk images", have, disks if have else "set SYS601_DISKS (needs " + ", ".join(names) + ")",
        "--disk")
    gs2 = Path(os.environ["GS2_BIN"]) if os.environ.get("GS2_BIN") else None
    gt, why = gstest_status()
    row("gstest", bool(gt), f"installed package, {gt}" if gt else why, "--console, tests")
    row("GSSquared", bool(gs2 and gs2.exists()),
        gs2 if gs2 and gs2.exists() else "set GS2_BIN to its binary (see README, The emulator)", "tests")
    if gs2 and gs2.exists():
        # (gstest is what talks to the emulator: it is asked what this one can do)
        mouse, detail = False, "gstest (above) is needed to look"
        if gt:
            from gstest.backend import BackendError
            from gstest.backends import gssquared
            try:
                client = gssquared.load_client(gs2)
                mouse = all(hasattr(client.Client, m) for m in gssquared.MOUSE_CLIENT)
                detail = (Path(client.__file__).parent if mouse else
                          "build GSSquared with MOUSEEVENT (gstest's README, The desktop driver), "
                          "or set GS2_ROOT")
            except BackendError as e:
                detail = str(e)
        row("  its debug client, with MOUSEEVENT", mouse, detail, "tests")
        roms = [gs2.parent / "resources", gs2.parent.parent / "share" / "GSSquared"]
        rom = next((r / "roms" / "apple2gs_rom3" / "main.rom" for r in roms
                    if (r / "roms" / "apple2gs_rom3" / "main.rom").exists()), None)
        row("  a ROM 03 image", bool(rom), rom or "copy yours to build/resources/roms/apple2gs_rom3/main.rom",
            "tests")
    for n in ("calc.po", "calc320.po", "calc320nofm.po"):
        f = HERE / "build" / n
        row(f"build/{n}", f.exists(), "" if f.exists() else "python3 build.py --disk --disk320", "tests")
    print(f"python {sys.version.split()[0]}" + ("" if sys.version_info >= (3, 10) else "  (3.10 or later needed)"))
    for what, ok, detail, needed in rows:
        print(f"{'ok     ' if ok else 'MISSING'} {what:36} {detail}" + ("" if ok else f"   [for: {needed}]"))
    return 0 if all(r[1] for r in rows) else 1


def gsmake(defines=(), quiet=False, makefile=None, targets=(), include=()) -> None:
    gs = find_gsasm()
    asm_inc, rez_inc = find_includes()
    if isinstance(gs, Path) and str(gs) not in sys.path:
        sys.path.insert(0, str(gs))
    from gsasm import mpwmake
    argv = ["-C", str(HERE), "-I", str(asm_inc), "-I", str(rez_inc)]
    for d in include:
        argv += ["-I", str(d)]
    if makefile:
        argv += ["-f", str(makefile)]
    for d in defines:
        argv += ["-D", d]
    argv += list(targets)
    (HERE / "build" / "obj").mkdir(parents=True, exist_ok=True)
    rc = mpwmake.main(argv)
    if rc:
        raise SystemExit(f"gsmake failed ({rc})")


def build(defines=(), disk: bool = False, disk_path: str | None = None,
          fonts: bool = True, disk320: bool = False):
    gsmake(defines)
    sys.path.insert(0, str(HERE / "tools"))
    from symmap import symbols
    (HERE / "build" / "calc.map").write_text(
        "".join(f"{off:06X} {name}\n" for off, name in symbols()))
    data = (HERE / "build" / "Calculator").read_bytes()
    rsrc = (HERE / "build" / "Calculator.rsrc").read_bytes()
    print(f"Calculator: data fork {len(data)} bytes, resource fork {len(rsrc)} bytes")
    if disk:
        sys.path.insert(0, str(HERE))
        from harness.disk import build_boot_hd
        p = build_boot_hd(disk_path or str(HERE / "build" / "calc.po"), nda=(data, rsrc),
                          fonts=fonts)
        print(f"boot disk: {p}")
    if disk320:
        gsmake(makefile=HERE / "tests" / "host320" / "makefile")
        host = ((HERE / "build" / "Host320").read_bytes(),
                (HERE / "build" / "Host320.rsrc").read_bytes())
        sys.path.insert(0, str(HERE))
        from harness.disk import build_boot_hd
        start = ("System/Start", *host, 0xB3, 0xDB03)
        for name, extra in (("calc320.po", [start]),
                            ("calc320nofm.po", [start, ("NoFontMgr", b"", None, 0x04, 0)])):
            p = build_boot_hd(str(HERE / "build" / name), nda=(data, rsrc), fonts=fonts,
                              extra=extra)
            print(f"320-mode disk: {p}")
    return data, rsrc


def console(disk: bool = True):
    """build/CalcTest: the console test target, its label map, and
    (unless disk=False) a disk that boots into it.  The guest runner it
    is assembled with, the checks, the map and the disk are gstest's."""
    find_gstest()
    gs = find_gsasm()
    if isinstance(gs, Path) and str(gs) not in sys.path:
        sys.path.insert(0, str(gs))              # (the gsasm gstest assembles with is ours)
    from gstest import guestbuild
    src = HERE / "test" / "calctest.aii"
    apple = [str(d) for d in find_includes()]
    try:
        guestbuild.check(src, include_dirs=[HERE / "src"], system_dirs=apple)
        runner = guestbuild.guest_dir()
        gsmake(targets=(":build:CalcTest",), include=(runner,))
        guestbuild.write_map(HERE / "build" / "calctest.map",
                             guestbuild.labels(src, "CALCTEST", include_dirs=[HERE / "src", *apple]))
    except guestbuild.GuestBuildError as e:
        sys.exit(f"build.py: {e}")
    data = (HERE / "build" / "CalcTest").read_bytes()
    print(f"CalcTest: {len(data)} bytes")
    if disk:
        sys.path.insert(0, str(HERE))
        from harness.disk import GOLDEN          # (which also finds a2til, for gstest's builder)
        from gstest.assets import AssetError
        from gstest.images import ImageError, build_system_image
        try:
            # The system disk this project already uses, if it is there
            # ($SYS601_DISKS, or gsasm's ref/); else wherever gstest
            # keeps its own ($GSTEST_ASSETS).
            p = build_system_image(str(HERE / "build" / "calctest.po"), start=data,
                                   system=str(GOLDEN) if GOLDEN.exists() else None)
        except (ImageError, AssetError) as e:
            sys.exit(f"build.py: {e}")
        print(f"console test disk: {p}")
    return data


README_TXT = """Calculator {version}
An Apple IIgs New Desk Accessory for GS/OS System 6

Basic, Scientific and Programmer modes, RPN, a paper tape, copy and
paste, and keyboard entry, after the present-day macOS Calculator.
Classic mode is Apple's own decimal Calculator, key for key.

To install: copy Calculator into the System/Desk.Accs folder of your
boot disk (in the Finder, drag it there) and restart. It is then in
the Apple menu.

It needs System 6 and about 105K of free memory while it is open. The
display uses Helvetica 20 when it is installed, and digits of its own
otherwise.

Source, documentation and newer versions:
{url}

Copyright (c) 2026 Matt Jenkins. MIT licence.
"""
HOME_URL = "https://github.com/emdeejay/gscalc"


def version() -> str:
    """The version in src/calc.r's rVersion, as "0.5.0"."""
    import re
    m = re.search(r"resource rVersion.*?\{\s*(\d+),\s*(\d+),\s*(\d+),", (HERE / "src" / "calc.r").read_text(), re.S)
    major, minor, bug = m.groups()
    return f"{major}.{minor}.{bug}"


def release(data: bytes, rsrc: bytes) -> None:
    """build/release/Calc.<version>.shk and .po: what a user
    downloads.  Both hold the NDA (both forks) and a ReadMe only, on a
    data volume with empty boot blocks, so nothing in them is Apple's."""
    sys.path.insert(0, str(HERE))
    from harness.disk import prodos
    from a2til import nufx
    v = version()
    out = HERE / "build" / "release"
    out.mkdir(parents=True, exist_ok=True)
    readme = README_TXT.format(version=v, url=HOME_URL).replace("\n", "\r").encode("ascii")
    po, shk = out / f"Calc.{v}.po", out / f"Calc.{v}.shk"
    # (names ProDOS takes as they are: 15 characters, letters, digits, periods)
    import re
    assert all(re.fullmatch(r"[A-Za-z][A-Za-z0-9.]{0,14}", f.name) for f in (po, shk)), (po.name, shk.name)
    prodos.create(str(po), "Calculator", blocks=1600)
    vol = prodos.Volume(str(po))
    vol.write_file("/Calculator/Calculator", data, file_type=0xB8, aux_type=0, resource=rsrc)
    vol.write_file("/Calculator/ReadMe", readme, file_type=0x04, aux_type=0)
    vol.flush()
    vol.close()
    shk.unlink(missing_ok=True)
    nufx.create(str(shk))
    with nufx.NufxArchive(str(shk)) as arc:
        arc.write_file("/Calculator", data, file_type=0xB8, aux_type=0, resource=rsrc)
        arc.write_file("/ReadMe", readme, file_type=0x04, aux_type=0)
    for f in (shk, po):
        print(f"release: {f}  ({f.stat().st_size} bytes)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-D", dest="defines", action="append", default=[])
    ap.add_argument("--disk", action="store_true")
    ap.add_argument("--disk320", action="store_true")
    ap.add_argument("--console", action="store_true",
                    help="also build the console test target and its boot disk")
    ap.add_argument("--no-fonts", action="store_true")
    ap.add_argument("--release", action="store_true",
                    help="also write the downloads: build/release/Calc.<version>.shk and .po")
    ap.add_argument("--check", action="store_true",
                    help="list what building, disk-making and testing need, and what is missing")
    args = ap.parse_args(argv)
    if args.check:
        sys.exit(check())
    if args.console:
        # Before anything else is looked for: an environment whose gstest is
        # stale may well lack gsasm too (gstest's install brings it), and
        # "gsasm not found" would then hide the one thing to do about both.
        find_gstest()
    data, rsrc = build(args.defines, args.disk, fonts=not args.no_fonts, disk320=args.disk320)
    if args.console:
        console()
    if args.release:
        if args.defines:
            sys.exit("build.py: --release builds without -D defines")
        release(data, rsrc)


if __name__ == "__main__":
    main()
