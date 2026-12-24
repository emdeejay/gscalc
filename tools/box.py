"""box.py -- run the emulator tests on another machine over ssh.

The tests need only a GSSquared binary and Python, and no display, so a
many-core Linux box runs every suite at once (tests/all.py there).

    python3 tools/box.py setup            # once: build GSSquared there
    python3 tools/box.py run tests/test_calc.py -k paste
    python3 tools/box.py all [name ...]   # every suite, in parallel
    python3 tools/box.py sh 'uptime'

`run` and `all` first copy this checkout's tests, harness and built
disks (build/*.po, build/calc.map: build those here first, with
build.py --disk --disk320) to the box.  Logs come back to build/box/,
screenshots to build/shots/.

    GSCALC_BOX       the ssh host (or put it in the file .box-host)
    GSCALC_BOX_DIR   directory on the box (default gscalc, in $HOME)
    GS2_SRC          for `setup`: a GSSquared checkout at its release
                     1.2.0 (c4f451bb) or later and your ROMs in
                     build/resources/roms

The box needs python3 (3.10+), cmake, ninja, a C++ compiler, rsync and
the libraries SDL builds against (on Debian: libasound2-dev libpulse-dev
libudev-dev libx11-dev libwayland-dev libgl-dev).  Everything stays
under GSCALC_BOX_DIR; `setup` installs no system packages (the one
header set usually missing, libcurl's, is unpacked beside the source).

Not yet brought up to gstest (a follow-up): the tests now need gstest
(requirements-test.txt), and `setup` does not install it on the box,
nor do `run` and `all` copy that file or use anything but the box's
bare python3.  On a box with no gstest the suites stop at once and say
so (harness/gstestdep.py); install requirements-test.txt into that
python3 yourself until this is done.
"""
import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_HOST_FILE = ROOT / ".box-host"
BOX = os.environ.get("GSCALC_BOX") or (_HOST_FILE.read_text().strip() if _HOST_FILE.exists() else "")
DIR = os.environ.get("GSCALC_BOX_DIR", "gscalc")
SSH = ["ssh", "-o", "BatchMode=yes", BOX]


def sh(cmd, **kw):
    return subprocess.run(SSH + [cmd], **kw)


def remote(test_cmd):
    """The shell command that runs `test_cmd` (python args) on the box."""
    speed = os.environ.get("GS2_SPEED")              # (passed on: e.g. ludicrous)
    return (f"cd {DIR}/repo && GS2_BIN=$HOME/{DIR}/gssquared/build/GSSquared "
            + (f"GS2_SPEED={shlex.quote(speed)} " if speed else "")
            + f"python3 -u {test_cmd}")


def sync():
    """Copy the code (exactly: deletions too) and the built disks.
    Nothing else on the box is touched, so a run in progress there keeps
    its logs."""
    code = ["harness", "tests", "tools", "src"]         # (src: the soak test reads it)
    built = ["build/calc.po", "build/calc320.po", "build/calc320nofm.po", "build/calc.map"]
    missing = [f for f in code + built if not (ROOT / f).exists()]
    if missing:
        sys.exit(f"missing {missing}: run build.py --disk --disk320 first")
    sh(f"mkdir -p {DIR}/repo/build", check=True)
    subprocess.run(["rsync", "-aR", "--delete", "--exclude", "__pycache__", "--exclude", "host320",
                    *code, f"{BOX}:{DIR}/repo/"], cwd=ROOT, check=True)
    subprocess.run(["rsync", "-aR", *built, f"{BOX}:{DIR}/repo/"], cwd=ROOT, check=True)


def fetch_shots():
    subprocess.run(["rsync", "-a", f"{BOX}:{DIR}/repo/build/shots/", str(ROOT / "build" / "shots") + "/"],
                   stderr=subprocess.DEVNULL)


def setup():
    src = os.environ.get("GS2_SRC")
    if not src or not (Path(src) / "CMakeLists.txt").exists():
        sys.exit("set GS2_SRC to a GSSquared checkout at its release 1.2.0 (c4f451bb) or later")
    roms = Path(src) / "build" / "resources" / "roms" / "apple2gs_rom3" / "main.rom"
    if not roms.exists():
        sys.exit(f"no ROM 03 image at {roms}")
    sh(f"mkdir -p {DIR}/gssquared {DIR}/sysroot/debs", check=True)
    subprocess.run(["rsync", "-a", "--delete", "--exclude", "/build", "--exclude", ".git",
                    "--exclude", "/Docs", "--exclude", "/RPMS", src.rstrip("/") + "/",
                    f"{BOX}:{DIR}/gssquared/"], check=True)
    script = f"""set -e
cd $HOME/{DIR}/sysroot/debs
ls libcurl4-openssl-dev_*.deb >/dev/null 2>&1 || apt-get download libcurl4-openssl-dev
for d in *.deb; do dpkg -x $d ..; done
cd $HOME/{DIR}/gssquared
S=$HOME/{DIR}/sysroot/usr
cmake -G Ninja -DCMAKE_BUILD_TYPE=Release -DCURL_INCLUDE_DIR=$S/include/x86_64-linux-gnu \\
    -DCURL_LIBRARY=/usr/lib/x86_64-linux-gnu/libcurl.so.4 -S . -B build > cmake.log 2>&1
nice cmake --build build --target GSSquared -j $(( $(nproc) - 2 )) > build.log 2>&1 || {{ tail -30 build.log; exit 1; }}
ls -la build/GSSquared
"""
    sh(script, check=True)
    # the ROMs and other resources the binary looks for beside itself
    subprocess.run(["rsync", "-a", str(Path(src) / "build" / "resources") + "/",
                    f"{BOX}:{DIR}/gssquared/build/resources/"], check=True)
    # (a Linux build looks for them in ../share/GSSquared)
    sh(f"mkdir -p {DIR}/gssquared/share && ln -sfn ../build/resources {DIR}/gssquared/share/GSSquared",
       check=True)
    print("box ready")


def run(args):
    sync()
    r = sh(remote(" ".join(shlex.quote(a) for a in args)))
    fetch_shots()
    return r.returncode


def run_all(only=()):
    sync()
    r = sh(remote("tests/all.py " + " ".join(shlex.quote(a) for a in only)))
    out = ROOT / "build" / "box"
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["rsync", "-a", f"{BOX}:{DIR}/repo/build/logs/", str(out) + "/"])
    fetch_shots()
    print(f"logs in {out}")
    return r.returncode


def main():
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if not BOX:
        sys.exit("box.py: no host -- set GSCALC_BOX, or write it to .box-host")
    if cmd == "setup":
        return setup()
    if cmd == "run" and args:
        return run(args)
    if cmd == "all":
        return run_all(args)
    if cmd == "sh" and args:
        return sh(" ".join(args)).returncode
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
