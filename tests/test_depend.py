#!/usr/bin/env python3
"""The console tests' dependency on gstest, and what they make of its
results: tests that need no emulator and no build.

    python3 tests/test_depend.py [-v]

Each is here because the thing it checks was once broken: a stale gstest that passed for the right
one, a module that merely had its name, a test that was never run
counted as passed, fidelity.py's self-test needing gstest, and
ConsoleCalc passing on keywords gstest does not take.  And from the
repairs of those: a repair command that left the build without an
assembler, "gsasm not found" said before the stale gstest was, the
emulator chosen by changing the process's environment, and `backend`
and `extra_args` not passed on.

harness/calctest.py imports without gstest and asks for it when a
machine is wanted (ConsoleCalc()), so "the tests" below means that.

Most run a fresh Python on a made-up `gstest` put first on its path,
so they don't depend on which gstest, if any, is installed here.  The
two that look at results need the real one and are skipped without it.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

# a gstest good enough to import harness/calctest.py against
GOOD = '''
__version__ = "0.1.0.dev{rev}"
CONTRACT_VERSION = {contract}
{revision}
def launch(*a, **kw):
    raise AssertionError("launched")
class Runner:
    pass
class VectorResult:
    pass
'''


# ...and its batch API, as far as harness/gstestdep.py looks for it
BATCH = {"batch": "def run_cases(boot, table, *, check=None, probes=(), max_out=256, timeout=30, "
                  "setup=None, shards=1, on_result=None, per_batch=32):\n    pass\n"
                  "class Case:\n    pass\ndef cases(result):\n    pass\n"
                  "class RunnerHang:\n    pass\n",
         "shard": "def map_jobs(*a, **kw):\n    pass\n",
         "runner": "def boot(*a, **kw):\n    pass\n",
         "xunit": "def junit_xml(*a, **kw):\n    pass\nclass Case:\n    pass\n",
         # ...and the desktop driver, which the window's tests use
         "desktop": "def launch(*a, **kw):\n    pass\nclass Desktop:\n    pass\n"
                    "class Popup:\n    pass\n",
         "screen": "class Screenshot:\n    pass\ndef bytes_png(*a):\n    pass\n",
         "daemon": "def serve(*a, **kw):\n    pass\n"}
DESKTOP = ("desktop", "screen", "daemon")
EMULATED = "class Emulated:\n    pass\n"


def fake(dir, body, as_file=False, batch=BATCH):
    """Put a `gstest` in `dir`: a package, or (as_file) a gstest.py.
    A package that has GOOD's names gets the batch API too (`batch`:
    {module: its source}, None for none of it)."""
    if as_file:
        (Path(dir) / "gstest.py").write_text(body)
    else:
        (Path(dir) / "gstest").mkdir()
        whole = "def launch" in body and batch is not None
        (Path(dir) / "gstest" / "__init__.py").write_text(body + (EMULATED if whole else ""))
        for name, text in (batch or {}).items() if whole else ():
            (Path(dir) / "gstest" / f"{name}.py").write_text(text)


def python(code_or_script, *args, path=None, cwd=ROOT):
    """Run a Python that sees no installed packages (-S), only `path`.
    -> (exit status, everything it printed)."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    if path:
        env["PYTHONPATH"] = str(path)
    argv = [sys.executable, "-S"]
    argv += [str(code_or_script)] if str(code_or_script).endswith(".py") else ["-c", code_or_script]
    r = subprocess.run(argv + list(args), cwd=cwd, env=env, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


IMPORT = "import sys; sys.path.insert(0, '.'); import harness.calctest"
# what every console test does first
LAUNCH = IMPORT + "; harness.calctest.ConsoleCalc()"
# the first thing build.py --console does, without the build before it
BUILD = "import sys; sys.path.insert(0, '.'); import build; build.find_gstest()"


class WhichGstest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def both(self):
        """What the build and the tests each say -> [(exit, text)]."""
        return [python(BUILD, path=self.dir), python(LAUNCH, path=self.dir)]

    def test_the_one_needed(self):
        from harness.gstestdep import REVISION
        fake(self.dir, GOOD.format(rev=REVISION, contract=1, revision=f"REVISION = {REVISION}"))
        rc, out = python(LAUNCH, path=self.dir)
        self.assertIn("AssertionError: launched", out)       # (the made-up launch was reached)
        rc, out = python(BUILD + "; print('found', build.find_gstest())", path=self.dir)
        self.assertEqual((rc, out.strip()), (0, f"found 0.1.0.dev{REVISION}"))

    def test_an_earlier_install_is_named_as_one(self):
        """gstest's first commits all called themselves 0.1.0
        and had no REVISION; pip kept one in place of the pinned commit,
        and the build then failed inside gstest."""
        fake(self.dir, GOOD.format(rev=0, contract=1, revision="").replace(".dev0", ""))
        for rc, out in self.both():
            self.assertNotEqual(rc, 0)
            self.assertIn("gstest 0.1.0 (revision 1", out)
            self.assertIn("older than this project needs", out)
            self.assertIn("reinstall gstest: pip install --force-reinstall "
                          "-r requirements-test.txt", out)
            self.assertNotIn("Traceback", out)

    def test_the_repair_it_names_leaves_a_toolchain(self):
        """The command the diagnostic gave was pip's
        --force-reinstall --no-deps, which replaces gstest and installs
        nothing it needs.  From an environment with only an old gstest
        that left no gsasm and no a2til, and the console build stopped
        at "gsasm not found".  No place that names the repair says
        --no-deps now, and each says what it brings.  (The command
        itself, run in such an environment: the pull request's
        description has the measurement.)"""
        from harness import gstestdep
        self.assertNotIn("--no-deps", gstestdep.REINSTALL)
        self.assertIn("pip install --force-reinstall -r requirements-test.txt", gstestdep.REINSTALL)
        self.assertIn("uv pip install --reinstall-package gstest -r requirements-test.txt",
                      gstestdep.REINSTALL)
        self.assertIn("gsasm and a2til", gstestdep.REINSTALL)
        for name in ("README.md", "requirements-test.txt"):
            text = (ROOT / name).read_text()
            self.assertIn("pip install --force-reinstall -r requirements-test.txt", text, name)
            self.assertNotIn("--force-reinstall --no-deps", text, name)
        fake(self.dir, GOOD.format(rev=0, contract=1, revision="").replace(".dev0", ""))
        for rc, out in self.both():
            self.assertNotIn("--no-deps", out)
            self.assertIn("that brings gsasm and a2til too", out)

    def test_a_stale_gstest_is_reported_before_a_missing_gsasm(self):
        """`build.py --console` looked for gsasm first, and
        in an environment with an old gstest and no gsasm said "gsasm
        not found", which hid the diagnostic that names the repair for
        both.  The whole command, with no gsasm to be found."""
        no_gsasm = ("import sys; sys.path.insert(0, '.'); import build\n"
                    "def gone(fatal=True):\n"
                    "    sys.exit('build.py: gsasm not found -- ' + build.GSASM_HOW)\n"
                    "build.find_gsasm = gone\n"
                    "build.main(['--console'])\n")
        fake(self.dir, GOOD.format(rev=0, contract=1, revision="").replace(".dev0", ""))
        rc, out = python(no_gsasm, path=self.dir)
        self.assertNotEqual(rc, 0)
        self.assertIn("build.py: gstest 0.1.0 (revision 1", out)
        self.assertIn("older than this project needs", out)
        self.assertIn("pip install --force-reinstall -r requirements-test.txt", out)
        self.assertNotIn("gsasm not found", out)
        self.assertNotIn("Traceback", out)

    def test_and_a_missing_gsasm_is_still_reported(self):
        # (the right gstest, and no gsasm: that is then what is wrong, and is said)
        from harness.gstestdep import REVISION
        no_gsasm = ("import sys; sys.path.insert(0, '.'); import build\n"
                    "def gone(fatal=True):\n"
                    "    sys.exit('build.py: gsasm not found -- ' + build.GSASM_HOW)\n"
                    "build.find_gsasm = gone\n"
                    "build.main(['--console'])\n")
        fake(self.dir, GOOD.format(rev=REVISION, contract=1, revision=f"REVISION = {REVISION}"))
        rc, out = python(no_gsasm, path=self.dir)
        self.assertNotEqual(rc, 0)
        self.assertIn("gsasm not found", out)
        self.assertNotIn("Traceback", out)
        # and a build that is not the console's does not ask for gstest at all
        rc, out = python(no_gsasm.replace("['--console']", "[]"), path=Path(self.dir) / "empty")
        self.assertIn("gsasm not found", out)
        self.assertNotIn("gstest", out)

    def test_one_revision_short(self):
        from harness.gstestdep import REVISION
        fake(self.dir, GOOD.format(rev=REVISION - 1, contract=1,
                                   revision=f"REVISION = {REVISION - 1}"))
        for rc, out in self.both():
            self.assertNotEqual(rc, 0)
            self.assertIn(f"(revision {REVISION - 1}", out)
            self.assertIn("reinstall gstest", out)

    def test_a_revision_that_has_not_the_batch_api(self):
        """The guard asked for "revision 4", and the
        desktop driver's line of gstest also calls a commit revision 4
        and has no gstest.batch.  The build passed, and the fuzz tests
        died on an import.  What the tests call is looked for by name."""
        from harness.gstestdep import REVISION
        good = GOOD.format(rev=REVISION, contract=1, revision=f"REVISION = {REVISION}")
        no_per_batch = dict(BATCH, batch=BATCH["batch"].replace(", per_batch=32", ""))
        # (every name there, and none of them to be had by name)
        by_position = dict(BATCH, batch=BATCH["batch"].replace(
            "(boot, table, *, check=None, probes=(), max_out=256, timeout=30, setup=None, "
            "shards=1, on_result=None, per_batch=32)",
            "(boot, table, check=None, probes=(), max_out=256, timeout=30, setup=None, "
            "shards=1, on_result=None, per_batch=32, /)"))
        self.assertIn(", /)", by_position["batch"])
        # (`probes` by position only, and **kwargs to take the keyword)
        behind_kwargs = dict(BATCH, batch=BATCH["batch"].replace(
            "(boot, table, *, check=None, probes=(), max_out=256, timeout=30, setup=None, "
            "shards=1, on_result=None, per_batch=32)", "(boot, table, probes, /, **kwargs)"))
        self.assertIn("probes, /, **kwargs", behind_kwargs["batch"])
        # (the gstest this project was pinned to before that one, which
        # is also 0.2.0.dev5 and revision 5, and has every name and keyword but this)
        superseded = dict(BATCH, batch=BATCH["batch"].replace("class RunnerHang:\n    pass\n", ""))
        self.assertNotIn("RunnerHang", superseded["batch"])
        # (the joining of gstest's two lines, revision 8: a gstest that says it is 8
        # and is the unit line alone, by its names, or the desktop line alone,
        # by its.  The real ones are 5 and 7 and are refused for that: below.)
        unit_alone = {k: v for k, v in BATCH.items() if k not in DESKTOP}
        desktop_alone = {k: v for k, v in BATCH.items() if k in DESKTOP}
        for batch, lacks in ((None, "no gstest.Emulated, gstest.batch, gstest.shard, gstest.runner, "
                                    "gstest.xunit, gstest.desktop, gstest.screen, gstest.daemon"),
                             (unit_alone, "no gstest.desktop, gstest.screen, gstest.daemon"),
                             (desktop_alone, "no gstest.batch, gstest.shard, gstest.runner, "
                                             "gstest.xunit"),
                             ({k: v for k, v in BATCH.items() if k != "batch"}, "no gstest.batch"),
                             (dict(BATCH, batch="x = 1\n"),
                              "no gstest.batch.run_cases, gstest.batch.Case, gstest.batch.cases"),
                             (no_per_batch, "no gstest.batch.run_cases(per_batch=)"),
                             (behind_kwargs, "no gstest.batch.run_cases(probes=), "
                                             "gstest.batch.run_cases(max_out=)"),
                             (superseded, "no gstest.batch.RunnerHang"),
                             (by_position, "no gstest.batch.run_cases(probes=), "
                                           "gstest.batch.run_cases(max_out=), "
                                           "gstest.batch.run_cases(timeout=), "
                                           "gstest.batch.run_cases(setup=), "
                                           "gstest.batch.run_cases(shards=), "
                                           "gstest.batch.run_cases(per_batch=)")):
            with self.subTest(lacks=lacks), tempfile.TemporaryDirectory() as d:
                fake(d, good if batch is not None else good + "# def launch\n", batch=batch or {})
                if batch is None:                          # (the package alone: no Emulated either)
                    (Path(d) / "gstest" / "__init__.py").write_text(good)
                for rc, out in (python(BUILD, path=d), python(LAUNCH, path=d)):
                    self.assertNotEqual(rc, 0)
                    self.assertIn(f"(revision {REVISION}", out)
                    self.assertIn("says it is new enough", out)
                    self.assertIn(lacks, out)
                    self.assertIn("reinstall gstest: pip install --force-reinstall "
                                  "-r requirements-test.txt", out)
                    self.assertNotIn("Traceback", out)

    def test_each_line_of_gstest_alone_is_refused_by_its_revision(self):
        """The desktop line's last gstest (0.2.0.dev7) and the unit
        line's (0.2.0.dev5), as they call themselves.
        And the pins before this one: 0.2.0rc1, revision 8, the first
        with both lines, and what came between it and 0.3.0 (10)."""
        from harness.gstestdep import REVISION
        self.assertEqual(REVISION, 11)
        for rev in (10, 8, 7, 5):
            with self.subTest(revision=rev), tempfile.TemporaryDirectory() as d:
                fake(d, GOOD.format(rev=rev, contract=1, revision=f"REVISION = {rev}"))
                for rc, out in (python(BUILD, path=d), python(LAUNCH, path=d)):
                    self.assertNotEqual(rc, 0)
                    self.assertIn(f"(revision {rev}", out)
                    self.assertIn("older than this project needs (revision 11)", out)
                    self.assertNotIn("Traceback", out)

    def test_the_installed_gstest_has_the_batch_api(self):
        """(with the real one, if it is here: what the pin must give)"""
        try:
            import gstest
        except ImportError:
            self.skipTest("gstest is not installed")
        from harness.gstestdep import batch_api_lacks
        self.assertEqual(batch_api_lacks(gstest), [])

    def test_the_guard_tells_the_pin_from_the_commits_before_it(self):
        """Two commits of gstest were both revision
        6, and this project pinned the second for a repair the first
        did not have: an install of the first passed the guard.  The
        pin was then the commit that made gstest revision 7 (0.2.0.dev7),
        the last of its repairs.  It is now the commit that joined the
        desktop driver's line of gstest with the unit layer's, revision
        8, and the guard asked for 8: everything before that pin, on
        either line, is revision 7 or less.  The pin is now the release
        0.3.0, revision 11, and the guard asks for 11."""
        from harness.gstestdep import REVISION
        self.assertGreaterEqual(REVISION, 11)
        fake(self.dir, GOOD.format(rev=6, contract=1, revision="REVISION = 6"))
        for rc, out in self.both():
            self.assertNotEqual(rc, 0)
            self.assertIn("(revision 6", out)
            self.assertIn("reinstall gstest", out)

    def test_another_contract(self):
        fake(self.dir, GOOD.format(rev=9, contract=2, revision="REVISION = 9"))
        for rc, out in self.both():
            self.assertNotEqual(rc, 0)
            self.assertIn("contract 2", out)
            self.assertIn("written for contract 1", out)

    def test_something_else_called_gstest(self):
        """A gstest.py on the path, with nothing of gstest's
        in it.  The build died formatting its own message
        (AttributeError: __version__) and the tests said gstest was not
        installed."""
        for as_file, body in ((True, "x = 1\n"), (False, "x = 1\n"), (True, "")):
            with self.subTest(as_file=as_file, body=body), tempfile.TemporaryDirectory() as d:
                fake(d, body, as_file=as_file)
                for rc, out in (python(BUILD, path=d), python(LAUNCH, path=d)):
                    self.assertNotEqual(rc, 0)
                    self.assertIn("is not the gstest package", out)
                    self.assertIn(f"{Path(d).name}/gstest{'.py' if as_file else '/__init__.py'}", out)
                    self.assertIn("it has no launch, Runner, VectorResult, CONTRACT_VERSION, "
                                  "__version__", out)
                    self.assertNotIn("Traceback", out)
                    self.assertNotIn("AttributeError", out)
                    self.assertNotIn("is not installed --", out)

    def test_a_gstest_that_will_not_import(self):
        fake(self.dir, "import no_such_module_at_all\n")
        for rc, out in self.both():
            self.assertNotEqual(rc, 0)
            self.assertIn("would not import", out)
            self.assertIn("no_such_module_at_all", out)
            self.assertNotIn("Traceback", out)

    def test_none_at_all(self):
        for rc, out in self.both():
            self.assertNotEqual(rc, 0)
            self.assertIn("gstest is not installed -- pip install -r requirements-test.txt", out)
            self.assertNotIn("Traceback", out)

    def test_the_check_lists_it(self):
        """build.py --check says the same, on its gstest line, and goes
        on to the lines after it."""
        fake(self.dir, "x = 1\n", as_file=True)
        rc, out = python(ROOT / "build.py", "--check", path=self.dir)
        self.assertIn("is not the gstest package", out)
        self.assertIn("GSSquared", out)
        self.assertNotIn("Traceback", out)

    def test_the_pin_is_a_release_with_what_is_needed(self):
        """requirements-test.txt names one release on PyPI, exactly, with
        the extras the README says it brings: the release
        harness/gstestdep.py says this project is made for.  (It was a
        git URL on a private server, at a commit or a tag; that form,
        and any other version, fail here.)"""
        from harness.gstestdep import RELEASE, REVISION, pinned
        lines = [ln for ln in (ROOT / "requirements-test.txt").read_text().splitlines()
                 if ln and not ln.startswith("#")]
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], r"^gstest\[guest,images\]==\d+\.\d+\.\d+$")
        self.assertEqual((RELEASE, REVISION), ("0.3.0", 11))
        self.assertEqual(lines[0], f"gstest[guest,images]=={RELEASE}")
        self.assertEqual(pinned(), RELEASE)
        self.assertNotIn("git+", lines[0])
        self.assertNotIn("@", lines[0])
        readme = (ROOT / "README.md").read_text()
        self.assertIn("pip install -r requirements-test.txt", readme)
        self.assertIn("--force-reinstall -r requirements-test.txt", readme)

    def test_the_installed_gstest_is_the_release_pinned(self):
        """(with the real one, if it is here: an environment made from
        requirements-test.txt has that release and that revision)"""
        try:
            import gstest
        except ImportError:
            self.skipTest("gstest is not installed")
        from harness.gstestdep import RELEASE, REVISION
        self.assertEqual((gstest.__version__, gstest.REVISION), (RELEASE, REVISION))


class WithoutGstest(unittest.TestCase):
    """`tests/fidelity.py --selftest` is the comparison and
    the crash checks on made-up results and a stand-in machine.  It
    stopped at an import of the console harness on a checkout without
    gstest.  The harness imports without it now, and its stand-in
    machine needs none."""

    def test_the_harness_imports(self):
        rc, out = python(IMPORT + "; print('imported')")
        self.assertEqual((rc, out.strip()), (0, "imported"))

    def test_the_stand_in_machine_works(self):
        rc, out = python(IMPORT + "; print('failures:', harness.calctest.selftest())")
        self.assertEqual((rc, out.strip()), (0, "failures: []"))

    def test_fidelity_selftest(self):
        rc, out = python(ROOT / "tests" / "fidelity.py", "--selftest")
        self.assertEqual(rc, 0, out)
        self.assertIn("1 differ, 2 crashed: as it should be", out)
        self.assertNotIn("WRONG", out)
        self.assertNotIn("SELF-TEST FAILED", out)

    def test_a_machine_still_needs_it(self):
        rc, out = python(LAUNCH)
        self.assertNotEqual(rc, 0)
        self.assertIn("the console tests need gstest: gstest is not installed", out)
        self.assertNotIn("Traceback", out)


try:
    import gstest
    from harness.gstestdep import need_gstest
    need_gstest()
    HAVE = True
except Exception:                                    # noqa: BLE001  (any reason at all)
    HAVE = False


@unittest.skipUnless(HAVE, "needs the gstest that requirements-test.txt pins")
class Table(unittest.TestCase):
    """tests/test_console.py's table counted a test that was
    never run as passed, because it had no failures."""

    NAMES = ["engine.adds", "runner.fails-on-purpose", "runner.crashes-on-purpose",
             "runner.after-the-crash"]

    def calc(self, results, names=None):
        class Run:
            pass

        class C:
            run_ = Run()
        C.run_.names = names or self.NAMES
        C.run_.run_tests = lambda: results
        return C()

    def result(self, i, outcome, kinds=()):
        from gstest.runner import Failure, TestResult
        return TestResult(i, self.NAMES[i], outcome,
                          [Failure(k, 1, 1, 2, 0x040100) for k in kinds])

    def as_expected(self):
        return [self.result(0, "pass"),
                self.result(1, "fail", ["AssertEqW", "AssertStr", "AssertMem"]),
                self.result(2, "crash", ["crash"]),
                self.result(3, "pass")]

    def count(self, results, names=None):
        import contextlib
        import io
        import test_console
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            n = test_console.table(self.calc(results, names), False)
        return n, said.getvalue()

    def test_as_expected(self):
        self.assertEqual(self.count(self.as_expected()), (0, ""))

    def test_a_test_that_was_not_run_is_not_ok(self):
        """The case: the crash test hangs, and the one after
        it comes back "not run" with no failures."""
        r = self.as_expected()
        r[2] = self.result(2, "hang", ["hang"])
        r[3] = self.result(3, "not run")
        n, said = self.count(r)
        self.assertEqual(n, 2)
        self.assertIn("FAIL table runner.after-the-crash: not run", said)
        self.assertIn("FAIL table runner.crashes-on-purpose: hang", said)

    def test_nor_one_whose_result_was_lost(self):
        r = self.as_expected()
        r[0] = self.result(0, "lost")
        self.assertEqual(self.count(r)[0], 1)

    def test_nor_one_that_is_not_there(self):
        n, said = self.count(self.as_expected()[:3])
        self.assertEqual(n, 1)
        self.assertIn("FAIL table runner.after-the-crash: no result", said)

    def test_the_wrong_kind_of_failure(self):
        r = self.as_expected()
        r[1] = self.result(1, "fail", ["AssertEqW"])
        self.assertEqual(self.count(r)[0], 1)
        r = self.as_expected()
        r[2] = self.result(2, "pass")
        self.assertEqual(self.count(r)[0], 1)


@unittest.skipUnless(HAVE, "needs the gstest that requirements-test.txt pins")
class Keywords(unittest.TestCase):
    """ConsoleCalc(gs2_bin=...) reached gstest.launch, which
    has no such keyword, as a TypeError from inside it.  And the second
    look at its repair: the binary was chosen by setting $GS2_BIN for
    the length of the launch, which two launches at once got wrong, and
    `backend` and `extra_args` were refused."""

    def setUp(self):
        import harness.calctest as ct
        self.ct = ct
        self.seen = []
        self.was = ct.launch

        def launch(image, **kw):
            self.seen.append((kw, os.environ.get("GS2_BIN")))
            raise RuntimeError("stop here")
        ct.launch = launch
        self.addCleanup(setattr, ct, "launch", self.was)

    def test_gs2_bin_names_the_binary_for_the_launch(self):
        before = os.environ.get("GS2_BIN")
        with self.assertRaisesRegex(RuntimeError, "stop here"):
            self.ct.ConsoleCalc(gs2_bin="/opt/gs2/GSSquared")
        kw, env = self.seen[0]
        self.assertEqual(kw["binary"], "/opt/gs2/GSSquared")     # handed to launch,
        self.assertNotIn("gs2_bin", kw)
        self.assertEqual(env, before)                            # and the environment not used
        self.assertEqual(os.environ.get("GS2_BIN"), before)

    def test_without_it_the_environment_is_left_alone(self):
        before = os.environ.get("GS2_BIN")
        with self.assertRaisesRegex(RuntimeError, "stop here"):
            self.ct.ConsoleCalc()
        self.assertEqual(self.seen[0][1], before)
        self.assertIsNone(self.seen[0][0]["binary"])             # (gstest then reads $GS2_BIN)

    def test_two_launches_at_once_each_get_their_own_binary(self):
        """Two threads: A asks for
        /opt/A/GSSquared and B for /opt/B/GSSquared, and each is inside
        launch while the other is.  A saw B's binary, B saw the
        default, and the process was left pointing at A's.  Each sees
        its own, and $GS2_BIN is never written."""
        import threading
        inside = threading.Barrier(2, timeout=20)
        seen, errors = {}, []

        def launch(image, **kw):
            inside.wait()                    # both launches are in progress at once
            seen[threading.current_thread().name] = (kw.get("binary"), os.environ.get("GS2_BIN"))
            inside.wait()
            raise RuntimeError("stop here")
        self.ct.launch = launch

        def start(binary):
            try:
                self.ct.ConsoleCalc(gs2_bin=binary)
            except RuntimeError:
                pass
            except Exception as e:           # noqa: BLE001
                errors.append(e)
        default = "/opt/default/GSSquared"
        was = os.environ.get("GS2_BIN")
        os.environ["GS2_BIN"] = default
        try:
            threads = [threading.Thread(target=start, args=(f"/opt/{n}/GSSquared",), name=n)
                       for n in "AB"]
            for t in threads:
                t.start()
            for t in threads:
                t.join(30)
            self.assertEqual(errors, [])
            self.assertEqual(seen, {"A": ("/opt/A/GSSquared", default),
                                    "B": ("/opt/B/GSSquared", default)})
            self.assertEqual(os.environ["GS2_BIN"], default)
        finally:
            if was is None:
                del os.environ["GS2_BIN"]
            else:
                os.environ["GS2_BIN"] = was
        import inspect
        self.assertNotIn("os.environ[", inspect.getsource(self.ct))     # (nothing there writes it)

    def test_backend_and_extra_args_are_passed_on(self):
        """ConsoleCalc(backend="gssquared") and
        ConsoleCalc(extra_args=["-s"]) raised TypeError, so a caller
        could no longer override $GSTEST_BACKEND for one machine or
        choose GSSquared's sleep mode."""
        with self.assertRaisesRegex(RuntimeError, "stop here"):
            self.ct.ConsoleCalc(backend="gssquared", extra_args=["-s"])
        kw = self.seen[0][0]
        self.assertEqual((kw["backend"], kw["extra_args"]), ("gssquared", ["-s"]))
        with self.assertRaisesRegex(RuntimeError, "stop here"):
            self.ct.ConsoleCalc()
        kw = self.seen[1][0]
        self.assertEqual((kw["backend"], kw["extra_args"]), (None, []))

    @unittest.skipUnless(HAVE, "needs the gstest that requirements-test.txt pins")
    def test_only_what_launch_takes_is_passed(self):
        import inspect
        with self.assertRaisesRegex(RuntimeError, "stop here"):
            self.ct.ConsoleCalc(machine="rom01", breakpoints=False, headless=True, speed="2.8",
                                gs2_bin="/opt/gs2/GSSquared", backend="gssquared",
                                extra_args=["-s"])
        kw = self.seen[0][0]
        self.assertEqual((kw["machine"], kw["breakpoints"], kw["headless"], kw["speed"]),
                         ("rom01", False, True, "2.8"))
        self.assertLessEqual(set(kw), set(inspect.signature(gstest.launch).parameters))

    @unittest.skipUnless(HAVE, "needs the gstest that requirements-test.txt pins")
    def test_the_pinned_gstest_gives_its_backend_the_binary(self):
        """The other end of it, in the gstest that is installed: its
        launch() hands the binary ConsoleCalc names, and the arguments,
        to the GSSquared backend, and $GS2_BIN (pointing somewhere
        else) is neither used nor changed.  (That the backend then runs
        that binary is gstest's to test, and it does.)"""
        from unittest import mock
        from gstest.backends import gssquared
        self.ct.launch = self.was
        got = {}

        class Stop(Exception):
            pass

        class Recorder:
            def __init__(self, image, **kw):
                got.update(kw)
                raise Stop
        with mock.patch.dict(os.environ, {"GS2_BIN": "/no/such/GSSquared"}), \
                mock.patch.object(gssquared, "GSSquared", Recorder):
            with self.assertRaises(Stop):
                self.ct.ConsoleCalc(gs2_bin="/opt/A/GSSquared", backend="gssquared",
                                    extra_args=["-s"])
            self.assertEqual(os.environ["GS2_BIN"], "/no/such/GSSquared")
        self.assertEqual((got["binary"], list(got["extra_args"])), ("/opt/A/GSSquared", ["-s"]))

    def test_anything_else_is_refused_by_name_before_the_launch(self):
        with self.assertRaisesRegex(TypeError, "no_such_keyword"):
            self.ct.ConsoleCalc(no_such_keyword=["--x"])
        self.assertEqual(self.seen, [])


@unittest.skipUnless(HAVE, "needs the gstest that requirements-test.txt pins")
class StandIn(unittest.TestCase):
    """With gstest here, the stand-in machine's results are gstest's own
    VectorResult, so a field Result reads that gstest renamed would show."""

    def test_it_is_made_of_the_real_thing(self):
        import harness.calctest as ct
        self.assertIs(ct._vector_result(), gstest.VectorResult)
        self.assertEqual(ct.selftest(), [])

    def test_fidelity_selftest_with_gstest(self):
        r = subprocess.run([sys.executable, str(ROOT / "tests" / "fidelity.py"), "--selftest"],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 differ, 2 crashed: as it should be", r.stdout)


if __name__ == "__main__":
    unittest.main()
