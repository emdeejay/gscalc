"""gstestdep.py -- which gstest the tests need, and a plain
answer when what `import gstest` finds is not it.

    from harness.gstestdep import need_gstest, GstestProblem
    gstest = need_gstest()        # the package, or GstestProblem saying what to do

gstest (https://github.com/emdeejay/gstest) is installed from what
requirements-test.txt names: a release on PyPI, pinned exactly, and
RELEASE here is that release (0.3.0; tests/test_depend.py holds the
requirement line to it).  gstest.REVISION is the number gstest raises
when it has something new for a program to ask for; its version is a
release version of its own (before 0.2.0rc1, 0.2.0.devN and 0.1.0.devN
up to revision 3 were the revision).  REVISION here is the one this
project was last made to work with, RELEASE's own, and the names below
are what it calls of it.

    python3 harness/gstestdep.py --pin    # the release the file pins, or why not

Why this is checked and not assumed: pip keeps an installed gstest when
it is asked for another commit that calls itself the same version, as
gstest's first commits all did (0.1.0).  A checkout that moved its pin
then went on running the old gstest, and failed somewhere obscure.

The repair it names reinstalls everything requirements-test.txt asks
for, gstest's extras (gsasm, a2til) with it.  It used to say --no-deps,
which replaced gstest alone: in an environment that had only an old
gstest, that left the console build without an assembler.
"""
from __future__ import annotations

RELEASE = "0.3.0"         # the release requirements-test.txt pins (pinned(), below)
REVISION = 11             # (3: launch(binary=, extra_args=); a guest of contract revision 3.
#                           From 3 gstest had two lines of work, and each numbered its
#                           installs from 4.  The desktop line, which the window tests
#                           drive the machine with:
#                           4: gstest.desktop.
#                           5: Popup.cancel, which Buttons.pick lets go with; and a button
#                              held until the machine has run, which the clicks rely on.
#                           6: an emulator that does not outlive the test that started it;
#                              Popup.cancel(error) and Popup.open(before=), which pick uses.
#                           7: only its keeper signals the emulator, and a failed attach
#                              leaves no directory.
#                           The unit line, which the console tests run on:
#                           4: gstest.batch and gstest.shard, Emulated timeouts, the full
#                              assertion set in the guest.
#                           5: batch.run_cases(per_batch=), batches made before shards, a
#                              timeout that is each case's own, a hang that keeps its
#                              batch's results.
#                           8: the first gstest with both (0.2.0rc1).  A gstest
#                              of either line alone is 7 or less, and is refused for that.
#                           9: the MAME backend.  10: an explicit public API.
#                           11: gstest 0.3.0, its first public release and the pinned one:
#                              results that fail closed, and GSSquared's release 1.2.0 as
#                              the emulator, which is what this project's CI now runs)
CONTRACT = 1
INSTALL = "pip install -r requirements-test.txt"
REINSTALL = ("pip install --force-reinstall -r requirements-test.txt "
             "(with uv: uv pip install --reinstall-package gstest -r requirements-test.txt); "
             "that brings gsasm and a2til too")
# what this project uses of the package: enough to tell it from
# something else that happens to be called gstest
USES = ("launch", "Runner", "VectorResult", "CONTRACT_VERSION", "__version__")
# (gstest.Emulated, gstest.batch and gstest.runner.boot came with revision 4, which the
# revision check below asks for: an older gstest is told so there, not called "not gstest")
#
# The data-driven road the fuzz and math tests run on, looked for by name once the
# revision says it should be there.  A revision number is a claim: gstest has had two
# lines of work that each called a commit "revision 4", and one of them has no
# gstest.batch.  (module or "" for the package, what it must have)
#
# RunnerHang (and BatchResult.hangs, which holds them) is what tells the gstest this
# project is pinned to from the ones before it that also call themselves revision 5 and
# 0.2.0.dev5: the harness reads `hangs`, and a gstest without it
# would let a batch that never ended pass for a clean run.  A capability looked for by
# name, not a version: gstest's version and revision numbers were not raised for it.
BATCH_API = (("", ("Emulated",)),
             ("batch", ("run_cases", "Case", "cases", "RunnerHang")),
             ("shard", ("map_jobs",)),
             ("runner", ("boot",)),
             ("xunit", ("junit_xml", "Case")),
             # ...and the desktop driver the window's tests drive the machine with
             # (harness/calc.py, tests/common.py, tools/shots.py, harness/daemon.py):
             # the unit line of gstest had every name above and none of these
             ("desktop", ("launch", "Desktop", "Popup")),
             ("screen", ("Screenshot", "bytes_png")),
             ("daemon", ("serve",)))
# ...and the keywords harness/calctest.py calls batch.run_cases with
RUN_CASES = ("probes", "max_out", "timeout", "setup", "shards", "per_batch")


# the one requirement line requirements-test.txt may have: gstest, both extras, one
# release exactly.  Not a range, not a pre-release, not a URL (a git URL is what it was
# while gstest was private, and CI then needed a token to install it)
PIN = r"gstest\[guest,images\]==(\d+\.\d+\.\d+)"


def pinned(path=None) -> str:
    """-> the gstest release `path` (requirements-test.txt) pins, "0.3.0".
    ValueError, saying what is there, unless the file's requirements are
    exactly one line of PIN's form."""
    import re
    from pathlib import Path
    path = Path(path) if path else Path(__file__).resolve().parent.parent / "requirements-test.txt"
    lines = [ln.strip() for ln in path.read_text().splitlines()]
    lines = [ln for ln in lines if ln and not ln.startswith("#")]
    m = re.fullmatch(PIN, lines[0]) if len(lines) == 1 else None
    if m is None:
        raise ValueError(f"{path}: expected one requirement, gstest[guest,images]==X.Y.Z, "
                         f"found: {'; '.join(lines) or 'none'}")
    return m.group(1)


class GstestProblem(Exception):
    """gstest is missing, is not gstest, or is not the one needed.  The
    message is for the person at the keyboard."""


def need_gstest():
    """-> the gstest package, checked.  Raises GstestProblem."""
    try:
        import gstest
    except ImportError as e:
        if getattr(e, "name", None) == "gstest":
            raise GstestProblem(f"gstest is not installed -- {INSTALL}") from e
        raise GstestProblem(f"gstest is installed but would not import ({e}) -- reinstall it: "
                            f"{REINSTALL}") from e
    where = getattr(gstest, "__file__", None) or ", ".join(getattr(gstest, "__path__", [])) or "?"
    lacks = [n for n in USES if not hasattr(gstest, n)]
    if lacks:
        raise GstestProblem(
            f"`import gstest` found {where}, which is not the gstest package (it has no "
            f"{', '.join(lacks)}): something earlier on the Python path has taken its name. "
            f"Move it out of the way (check PYTHONPATH and the current directory); if gstest "
            f"itself is not installed, {INSTALL}")
    if gstest.CONTRACT_VERSION != CONTRACT:
        raise GstestProblem(
            f"gstest {gstest.__version__} ({where}) speaks host-guest contract "
            f"{gstest.CONTRACT_VERSION}, and this project was written for contract {CONTRACT} -- "
            f"reinstall gstest: {REINSTALL}")
    have = getattr(gstest, "REVISION", 1)            # (its first commits had none)
    if not isinstance(have, int) or have < REVISION:
        raise GstestProblem(
            f"gstest {gstest.__version__} (revision {have}, {where}) is older than this project "
            f"needs (revision {REVISION}): an earlier install is still in place -- "
            f"reinstall gstest: {REINSTALL}")
    lacks = batch_api_lacks(gstest)
    if lacks:
        raise GstestProblem(
            f"gstest {gstest.__version__} (revision {have}, {where}) says it is new enough and "
            f"has not what this project's tests call of it (no "
            f"{', '.join(lacks)}): it is not the release requirements-test.txt pins -- "
            f"reinstall gstest: {REINSTALL}")
    return gstest


def batch_api_lacks(gstest) -> list:
    """What of BATCH_API and RUN_CASES `gstest` has not, by name."""
    import importlib
    import inspect
    lacks = []
    for module, names in BATCH_API:
        full = "gstest" + ("." + module if module else "")
        try:
            mod = importlib.import_module(full) if module else gstest
        except ImportError:
            lacks.append(full)
            continue
        lacks += [f"{full}.{n}" for n in names if not hasattr(mod, n)]
    if not any(x.startswith("gstest.batch") for x in lacks):
        # The call the harness makes, tried against the signature: a boot and a
        # table by position, and each keyword by name.  (Not "is there a parameter
        # of that name": one that can only be given by position is not callable so,
        # and with **kwargs behind it, `probes=` is taken, and the positional
        # `probes` is then missing: def run_cases(boot, table, probes, /, **kwargs).)
        try:
            sig = inspect.signature(importlib.import_module("gstest.batch").run_cases)
        except (TypeError, ValueError):
            sig = None
        takes = sig.parameters if sig is not None else {}
        by_name = (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
        any_name = any(p.kind is inspect.Parameter.VAR_KEYWORD for p in takes.values())
        for k in RUN_CASES:
            # a parameter of that name must be one a keyword reaches (Signature.bind
            # lets a keyword fill a positional-only parameter that has a default,
            # which a call does not); a name it has not must fall to **kwargs
            named = takes[k].kind in by_name if k in takes else any_name
            try:
                if sig is None:
                    raise TypeError
                sig.bind(object(), object(), **{k: None})
            except TypeError:
                named = False
            if not named:
                lacks.append(f"gstest.batch.run_cases({k}=)")
    return lacks


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] != ["--pin"] or len(sys.argv) > 3:
        sys.exit("usage: gstestdep.py --pin [requirements-test.txt]")
    try:
        print(pinned(*sys.argv[2:]))
    except (OSError, ValueError) as e:
        sys.exit(f"gstestdep: {e}")
