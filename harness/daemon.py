"""Keep one booted emulator around and run snippets in it.

    python3 -m harness.daemon serve &      # boots, opens the Calculator
    python3 -m harness.daemon run 'print(probe().display)'
    python3 -m harness.daemon stop
Snippets see: emu (the gstest.desktop.Desktop), shot, CalcProbe,
probe() (a CalcProbe, made once).  The serving and sending are gstest's
(gstest.daemon); this says what a snippet sees.
"""
import os
import sys
from pathlib import Path

if __package__ in (None, ""):                       # (run as a file, not with -m)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "harness"

from . import calc                                  # noqa: E402,F401  (checks for gstest)
from gstest import daemon                           # noqa: E402

SOCK = str(Path(os.environ.get("TMPDIR", "/tmp")) / "calc-daemon.sock")


def make():
    from .calc import CalcProbe, open_calculator, shot

    emu = open_calculator()
    cache = {}

    def probe():
        if "p" not in cache:
            cache["p"] = CalcProbe(emu)
        return cache["p"]
    return {"emu": emu, "shot": lambda n: shot(emu, n), "CalcProbe": CalcProbe,
            "probe": probe}, emu.close


def serve():
    daemon.serve(make, SOCK)


def send(code):
    return daemon.send(code, SOCK)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "serve":
        serve()
    elif cmd == "run":
        print(send(sys.argv[2]), end="")
    elif cmd == "stop":
        print(daemon.stop(SOCK))
