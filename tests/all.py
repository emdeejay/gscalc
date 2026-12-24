#!/usr/bin/env python3
"""Run every emulator suite, several at once (each boots its own
GSSquared, headless).

    python3 tests/all.py [-j N] [name ...]      # names: substrings of the list below

Logs go to build/logs/<name>.log; one line per suite is printed as it
finishes.  Exit status 1 if any failed.  Needs what tests/test_calc.py
needs (python3 build.py --check says what that is).
"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUITES = [
    ("calc", "tests/test_calc.py"),
    ("regress", "tests/test_regress.py"),
    ("320", "tests/test_320.py"),
    ("review", "tests/test_review.py"),
    ("math", "tests/test_math.py"),
    ("fuzz1", "tests/test_fuzz.py --seed 1 --n 150"),
    ("fuzz2", "tests/test_fuzz.py --seed 2 --n 150"),
    ("fuzz3", "tests/test_fuzz.py --seed 3 --n 150"),
    ("soak1", "tests/test_soak.py --seed 1 --n 4000"),
    ("soak2", "tests/test_soak.py --seed 2 --n 4000"),
]


def main():
    args = sys.argv[1:]
    jobs = os.cpu_count() or 2
    if "-j" in args:
        i = args.index("-j")
        jobs = int(args[i + 1])
        del args[i:i + 2]
    todo = [(n, c) for n, c in SUITES if not args or any(a in n for a in args)]
    out = ROOT / "build" / "logs"
    out.mkdir(parents=True, exist_ok=True)
    running, bad, t0 = [], 0, time.monotonic()

    def reap(block):
        nonlocal bad
        while running:
            for item in running:
                name, proc, log = item
                if proc.poll() is not None:
                    log.close()
                    lines = (out / f"{name}.log").read_text(errors="replace").strip().splitlines()
                    last = lines[-1] if lines else "(no output)"
                    print(f"{'ok  ' if proc.returncode == 0 else 'FAIL'} {name:8} {last[:150]}"
                          f"   [{time.monotonic() - t0:.0f}s]", flush=True)
                    bad += proc.returncode != 0
                    running.remove(item)
                    return
            if not block:
                return
            time.sleep(0.5)

    for name, cmd in todo:
        while len(running) >= jobs:
            reap(True)
        log = open(out / f"{name}.log", "w")
        running.append((name, subprocess.Popen([sys.executable, "-u", *cmd.split()], cwd=ROOT,
                                               stdout=log, stderr=subprocess.STDOUT), log))
    while running:
        reap(True)
    print(f"{len(todo)} suites, {bad} failed; logs in {out}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
