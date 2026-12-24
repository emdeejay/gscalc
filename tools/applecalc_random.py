#!/usr/bin/env python3
"""applecalc_random.py -- random key sequences through Apple's
Calculator (its window, tools/applecalc.py) and through ours in Classic
mode (the console target), compared key by key: the display after every
key of every sequence must be the same text.

    python3 tools/applecalc_random.py [--seed 7] [--n 500] [--jobs 4]
    python3 tools/applecalc_random.py --reuse      # Apple's side as last run

The sequences are tests/classic_ref.py's (the Classic fuzz generator):
numbers, operators, "=", Escape, and keys Apple's ignores.  Apple's side
is slow (a key at a time, a pause, a read of its memory), so it runs in
`--jobs` emulators at once, each on a copy of the disk, and is kept in
build/apple/random-<seed>-<n>.json.  A sequence that differs is put
through Apple's once more, slowly, before it is believed.

Exits 1 if any sequence differs.
"""
import argparse
import json
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tools")]
OUT = ROOT / "build" / "apple"


def apple_steps(a, keys, settle):
    a.emu.keyboard.type("\x1b")
    a.emu.wait(settle)
    out = []
    for k in keys:
        a.emu.keyboard.type(k)
        a.emu.wait(settle)
        out.append(a.display)
    return out


def worker(job):
    i, cases, settle = job
    import applecalc
    if not applecalc.DISK.exists():
        applecalc.build_disk()
    image = OUT / f"applecalc-{i}.po"
    shutil.copyfile(applecalc.DISK, image)
    a = applecalc.AppleCalc(image, settle=settle)
    try:
        return [(k, apple_steps(a, k, settle)) for k in cases]
    finally:
        a.close()
        image.unlink(missing_ok=True)


def apple_side(cases, jobs, settle):
    jobs = max(1, min(jobs, len(cases)))
    parts = [(i, cases[i::jobs], settle) for i in range(jobs)]
    got = {}
    with ProcessPoolExecutor(jobs) as ex:
        for part in ex.map(worker, parts):
            got.update(part)
    return got


def ours_side(cases):
    from harness.calctest import ConsoleCalc
    with ConsoleCalc() as c:
        c.reset("Classic")
        # (check: a crashed or cut vector raises, whatever it showed)
        return {k: r.steps for k, r in zip(cases, c.run(cases, prefix="\x1b", steps=True, check=True))}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--settle", type=float, default=0.3)
    ap.add_argument("--reuse", action="store_true", help="Apple's side from the last run")
    args = ap.parse_args(argv)
    import classic_ref
    cases = list(dict.fromkeys(classic_ref.classic_cases(args.seed, args.n)))
    OUT.mkdir(parents=True, exist_ok=True)
    cache = OUT / f"random-{args.seed}-{args.n}.json"
    t = time.time()
    if args.reuse and cache.exists():
        apple = json.loads(cache.read_text())
    else:
        apple = apple_side(cases, args.jobs, args.settle)
        cache.write_text(json.dumps(apple, indent=0))
    t_apple = time.time() - t
    ours = ours_side(cases)
    diff = [k for k in cases if apple[k] != ours[k]]
    if diff and not args.reuse:
        # (a read taken before Apple's had drawn: ask again, slowly)
        again = apple_side(diff, min(args.jobs, len(diff)), 1.0)
        apple.update(again)
        cache.write_text(json.dumps(apple, indent=0))
        diff = [k for k in diff if apple[k] != ours[k]]
    model = [k for k in cases if classic_ref.steps(k) != ours[k]]
    keys = sum(len(k) for k in cases)
    print(f"{len(cases)} sequences, {keys} keys (seed {args.seed}): Apple's in {t_apple:.0f} s")
    for k in diff:
        i = next((i for i, (x, y) in enumerate(zip(apple[k], ours[k])) if x != y), None)
        print(f"DIFFERS {k!r} at key {i}: Apple's {apple[k][i:i + 1]}, ours {ours[k][i:i + 1]}")
    for k in model:
        print(f"MODEL DIFFERS {k!r}: {classic_ref.steps(k)} / ours {ours[k]}")
    print(f"Apple's against ours (Classic): {len(diff)} of {len(cases)} sequences differ")
    print(f"the reference model against ours: {len(model)} differ")
    return 1 if diff or model else 0


if __name__ == "__main__":
    sys.exit(main())
