#!/usr/bin/env python3
"""Do the console test target and the NDA in its window agree?

    python3 tests/fidelity.py [--seed N] [--n N] [--also i,j,...]
    python3 tests/fidelity.py -k basic|sci|prog|rpn [--seed N] [--n N] [--json FILE]
                                              # one of tests/test_fuzz.py's generators,
                                              # step by step, down both roads
    python3 tests/fidelity.py -k math         # tests/test_math.py's whole grid, likewise:
                                              # every function button clicked in the window
    python3 tests/fidelity.py --selftest      # the comparison and the crash checks,
                                              # on made-up results and a stand-in machine
    python3 tests/fidelity.py --crashtest     # the window's crash check on the real
                                              # machine: a BRK and a STP put in the NDA
    python3 tests/fidelity.py --classic [--seed N] [--n N]

The same basic-fuzz cases (tests/test_fuzz.py's generator and seeds) go
through both: typed key by key into the NDA on the Finder's desktop,
and as one batch into CalcTest.  The display and the expression line
must be identical, case by case, and neither may have crashed in any:
the console can crash after the display is written, and the window's
machine can halt after the NDA has acknowledged a case's last key, so
after every case the machine's own state is read (Calc.crash_state).  The console target is given the
display font's glyph widths as the NDA measured them (its DynTab), so
that both fit numbers to the display the same way; they are saved as
build/dyntab.bin, which tests/test_console.py then uses too.

With -k, the cases are a generator's own (tests/test_fuzz.py's
GENERATORS: the same objects its console run judges), and the
comparison is step by step: after every step of every case the display,
the expression line, the count of digits shown and the error flag must
be identical, the beeps each step made must be the same number, the
tape's last two lines must be identical where the generator checks the
tape, and the generator's own judgment of the case must come out the
same from what each road showed.  This is what stands behind running
the generators on the console alone: the window is driven here, key by
key and click by click, and nowhere else for them.

--classic: Classic mode instead: tests/classic_ref.py's random key
sequences, typed into the window and run on the console, the display
compared after every key.

Also prints how long each took.  Needs both disks (python3 build.py
--disk --console) and, for the window, a GSSquared with MOUSEEVENT.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from test_console import basic_cases, CMD, ESC          # noqa: E402
from harness.calctest import ConsoleCalc, WIDTHS, MODES, VectorFailed, fake_calc     # noqa: E402
from harness import calctest                             # noqa: E402


def compare(picked, scripts, gui, res):
    """Window results against console results.  -> (cases that differ,
    cases the console crashed in or cut short).  A crash is a failure
    whatever the display says: a BRK after the number is formatted
    leaves the right text behind it."""
    diff = crashed = 0
    for i, s, a, r in zip(picked, scripts, gui, res):
        b = (r.display, r.expr)
        if r.crashed or r.cut:
            crashed += 1
            print(f"CRASH  #{i} {s!r}: the console {'crashed' if r.crashed else 'output was cut short'}"
                  f"{'' if a != b else ' (with the same display as the window)'}")
        if a != b:
            diff += 1
            print(f"DIFFER #{i} {s!r}: window {a!r}, console {b!r}")
    return diff, crashed


# what Calc raises when the machine behind the window no longer answers
WINDOW_DEAD = (TimeoutError, AssertionError, OSError, RuntimeError)


def window_side(g, picked, scripts):
    """The window's side on the Calc `g`.  -> (results, why the window
    died or None).  After each case's display is read, the machine's
    state is read too (g.crash_state): the last key's acknowledgement
    is counted before the NDA returns to the system, so a machine that
    halts after it leaves the right display behind and says nothing.
    No key is sent to find out: whatever the last key was, the state
    after it is what is checked."""
    gui = []
    i = None
    try:
        g.reset("Basic")
        g.key("t", cmd=True)
        dead = g.crash_state()
        if dead:
            return gui, f"in the set-up: {dead}"
        for i, s in zip(picked, scripts):
            g.clear()
            g.run(s, stop_on_error=True)
            shown = (g.display, g.expr)
            dead = g.crash_state()                # (after the last key sent, whatever it was)
            if dead:
                return gui, f"after case #{i} {s!r}, its display reading {shown[0]!r}: {dead}"
            gui.append(shown)
    except WINDOW_DEAD as e:
        where = "in the set-up" if i is None else f"in case #{i} {scripts[len(gui)]!r}"
        return gui, f"{where}: {type(e).__name__}: {e}"
    return gui, None


def window_verdict(g, picked, scripts):
    """-> (exit status: 1 if the window's machine died, results, seconds)."""
    t0 = time.monotonic()
    gui, dead = window_side(g, picked, scripts)
    if dead:
        print(f"WINDOW HALTED {dead}")
        print(f"{len(scripts)} cases, {len(gui)} finished in the window before it halted")
    return (1 if dead else 0), gui, time.monotonic() - t0


class FakeWindow:
    """A stand-in for tests/common.Calc: every key is acknowledged and
    the display always reads "0", until the machine halts, which it
    does right after acknowledging its `halt_after_keys`-th key (None:
    never).  A halted machine leaves its memory as it was (the display
    still reads), acknowledges nothing more, and says so when its state
    is read."""

    def __init__(self, halt_after_keys=None):
        self.left, self.dead, self.sent = halt_after_keys, False, 0
        self.display, self.expr = "0", ""

    def key(self, ch, cmd=False, expect=1):
        if self.dead:
            raise TimeoutError("calculator never handled the event")
        self.sent += 1
        self.dead = self.sent == self.left        # (acknowledged, and then it halts)

    def crash_state(self):
        return "the processor is halted (a stand-in)" if self.dead else None

    def reset(self, mode="Basic"):
        self.key(ESC)

    def clear(self):
        self.key(ESC)
        self.key(ESC)

    def run(self, script, stop_on_error=False):
        for ch in script:
            self.key(ch)


def console_verdict(c, picked, scripts, gui, dyntab=None, note=""):
    """The console's side on the ConsoleCalc `c`, and the comparison.
    -> the exit status: 1 if any case differs, or if ANY vector run
    here crashed or was cut short, the set-up ones included."""
    try:
        if dyntab is not None:
            c.use_widths(dyntab)
        c.reset("Basic")                      # (raises VectorFailed on a crash)
        c.run([CMD + "t"], check=True)
        t0 = time.monotonic()
        res = c.run(scripts, stop_on_error=True, prefix=ESC + ESC)
        con_secs = time.monotonic() - t0
    except VectorFailed as e:
        print(f"SETUP FAILED on the console: {e}")
        return 1
    print(f"console: {len(scripts)} cases in {con_secs:.2f} s, {1000 * con_secs / len(scripts):.2f} ms each "
          f"({note}); display font widths "
          f"{'from the NDA' if dyntab is not None else 'built in (the NDA had no Font Manager)'}", flush=True)
    diff, crashed = compare(picked, scripts, gui, res)
    print(f"{len(scripts)} cases, {diff} differ, {crashed} crashed or cut short on the console")
    return 1 if diff or crashed else 0


def selftest():
    """compare() on made-up results: a console crash with the right
    display must count.  Then the whole console side on a stand-in
    machine (calctest.fake_calc): a crash or a cut in any vector it
    runs, set-up or case, must fail the run.  -> failures."""
    bad = calctest.selftest()
    for line in bad:
        print("SELF-TEST FAILED:", line)
    scripts, gui = ["1+1=", "2+2="], [("0", "")] * 2
    # console_verdict's run() calls: 0 the reset, 1 the tape toggle, 2 the cases
    for what, fail, want in (("nothing wrong", {}, 0),
                             ("the reset crashed, its state right", {0: "crash"}, 1),
                             ("the reset's output cut", {0: "cut"}, 1),
                             ("the tape toggle crashed", {1: "crash"}, 1),
                             ("the tape toggle's output cut", {1: "cut"}, 1),
                             ("a case crashed, its display right", {2: "crash"}, 1),
                             ("a case's output cut", {2: "cut"}, 1)):
        rc = console_verdict(fake_calc(fail), range(2), scripts, gui, None, "a stand-in machine")
        print(f"self-test: {what} -> exit {rc}{'' if rc == want else f'  WRONG, want {want}'}")
        if rc != want:
            bad.append(what)
    # the window's side: a machine that halts right after acknowledging a key.  The
    # keys sent for ["1+1=", "2+2="]: the reset's 1, the tape's 1, then 2 + 4 a case,
    # so the last key of all is the 14th, and no key follows it
    probe = FakeWindow()
    window_side(probe, range(2), scripts)
    if probe.sent != 14:
        bad.append(f"the window was sent {probe.sent} keys for two cases, not 14: a key was added")
    for what, keys, want, done in (("the window never halts", None, 0, 2),
                                   ("the window halts after the reset's key", 1, 1, 0),
                                   ("the window halts after the tape key", 2, 1, 0),
                                   ("the window halts after the first case's last key", 8, 1, 0),
                                   ("the window halts in the final case", 11, 1, 1),
                                   ("the window halts after the final 2+2=, the last key sent", 14, 1, 1)):
        rc, got, _ = window_verdict(FakeWindow(keys), range(2), scripts)
        ok = rc == want and len(got) == done and all(x == ("0", "") for x in got)
        print(f"self-test: {what} -> exit {rc}, {len(got)} case(s) kept"
              f"{'' if ok else f'  WRONG, want {want} and {done}'}")
        if not ok:
            bad.append(what)
    rc, got, _ = window_verdict(FakeWindow(8), range(1), ["1+1="])
    print(f"self-test: one case, the window halts after the final 1+1=, the last key sent -> exit {rc}"
          f"{'' if rc == 1 and not got else '  WRONG, want 1'}")
    if rc != 1 or got:
        bad.append("a halt after the final 1+1=")
    # (every key from the first to the last: none may be a place to halt unseen)
    unseen = [k for k in range(1, probe.sent + 1) if window_verdict(FakeWindow(k), range(2), scripts)[0] != 1]
    print(f"self-test: a halt after each of the {probe.sent} keys in turn -> "
          f"{'every one caught' if not unseen else f'UNSEEN after key(s) {unseen}'}")
    if unseen:
        bad.append(f"a halt after key(s) {unseen} was not caught")
    # Classic's window side: "12=" and "3=" are the reset's key, then 1+3 and 1+2
    probe = FakeWindow()
    classic_window(probe, ["12=", "3="])
    if probe.sent != 8:
        bad.append(f"Classic's window was sent {probe.sent} keys for two sequences, not 8: a key was added")
    unseen = [k for k in range(1, probe.sent + 1) if classic_window(FakeWindow(k), ["12=", "3="])[1] is None]
    clean = classic_window(FakeWindow(), ["12=", "3="])
    print(f"self-test: Classic's window, a halt after each of its {probe.sent} keys in turn -> "
          f"{'every one caught' if not unseen else f'UNSEEN after key(s) {unseen}'}; never halting -> "
          f"{len(clean[0])} sequences kept, {'no halt reported' if clean[1] is None else 'WRONG: ' + clean[1]}")
    if unseen or clean[1] is not None or len(clean[0]) != 2:
        bad.append("Classic's window side")
    if bad:
        return 1
    return selftest_compare()


def selftest_compare():
    class R:
        def __init__(self, display, crashed=False, cut=False):
            self.display, self.expr, self.crashed, self.cut = display, "1+1 =", crashed, cut
    gui = [("2", "1+1 =")] * 4
    res = [R("2"), R("2", crashed=True), R("2", cut=True), R("3")]
    got = compare(range(4), ["1+1="] * 4, gui, res)
    ok = got == (1, 2)
    print(f"self-test: 4 made-up cases (agree; agree but crashed; agree but cut; differ) -> "
          f"{got[0]} differ, {got[1]} crashed: {'as it should be' if ok else 'WRONG, want 1 and 2'}")
    return (0 if ok else 1) or selftest_stepped()


def selftest_stepped():
    """compare_stepped, window_lines and type_step on made-up results:
    a case one road has no result for,
    or has another case's result for; a beep the console made in a
    case's only step, and a counter that goes round; tape lines an
    earlier case left, and a whole turn of the tape; and a key the
    case says is dead.  -> exit status."""
    import contextlib
    import io
    from harness.calctest import Seen, Step, Stepped

    class Gen:
        name, tape = "stand-in", True

    class Case:
        def __init__(self, keys="1+1=", shows="2"):
            self.name, self.keys, self.shows = f"stand-in {keys}", keys, shows
            self.steps = [Step(keys, prefix=ESC + ESC, stop_on_error=True)]

        def judge(self, steps, final):
            return steps[-1].display == self.shows, [], steps[-1].display, self.shows
    one = Case()

    class WFinal:
        display, expr, digits, bad = "2", "1+1 =", 9, []

        def __init__(self, added, lines, index, steps):
            self.added, self.lines, self.index, self.steps = added, lines, index, steps
        is_of = WindowFinal.is_of

        def tape(self):
            return self.added

    class CFinal:
        display, expr, digits, _tape, crashed, cut = "2", "1+1 =", 9, True, False, False

        def __init__(self, lines, added):
            self._lines, self.lines = lines, added

        def tape(self):
            return list(self._lines)

        def tape_new(self):
            return list(self._lines[-self.lines:]) if self.lines else []

        def word(self, name):
            return {"Base": 10, "SepOn": 1, "TapeOn": 1}.get(name, 0)

        def raw(self, name):
            return bytes(10)
    mine = ["1+1 =", "= 2"]
    turn = [f"line {k}" for k in range(22)] + mine

    def window(beeps=(3, 3), added=mine, lines=None, index=0, case=one, shows="2"):
        return ([Seen("0", "", 9, 0, beeps[0]), Seen(shows, "1+1 =", 9, 0, beeps[1])],
                WFinal(list(added), len(added) if lines is None else lines, index, case.steps))

    def console(beeps=0, tape=mine, added=2, why=(), index=0, case=one, shows="2"):
        return Stepped([Seen(shows, "1+1 =", 9, 0, beeps)], CFinal(list(tape), added),
                       list(why), index=index, case=case.steps)
    bad = 0
    # 2*3= and 2x3=: the same answer by different keys (the first console
    # result given for both cases compared as no difference)
    star, cross = Case("2*3=", "6"), Case("2x3=", "6")
    both = [window(case=star, shows="6"), window(case=cross, shows="6", index=1)]
    for what, cases, w, c, want in (
            ("the two roads agree (each with its own count of beeps and its own tape before)",
             [one], [window()], [console()], 0),
            ("one case, and the console has no result for it", [one], [window()], [], 1),
            ("one case, and the window has no result for it", [one], [], [console()], 1),
            ("a beep on the console in the case's only step", [one], [window()],
             [console(beeps=1)], 1),
            ("a beep in the window in the case's only step", [one], [window(beeps=(3, 4))],
             [console()], 1),
            ("the same beep on both", [one], [window(beeps=(3, 4))], [console(beeps=1)], 0),
            ("one beep on each, and the window's counter goes from 65535 to 0", [one],
             [window(beeps=(65535, 0))], [console(beeps=1)], 0),
            ("an earlier case's lines on the console's tape, and none written by either",
             [one], [window(added=[])], [console(tape=["old =", "= 9"], added=0)], 0),
            ("lines written on the console and none in the window",
             [one], [window(added=[])], [console()], 1),
            ("a whole turn of the tape on the console (24 lines) and none in the window",
             [one], [window(added=[])], [console(tape=turn, added=24)], 1),
            ("a whole turn of the tape on both", [one], [window(added=turn, lines=24)],
             [console(tape=turn, added=24)], 0),
            ("the window looked at after no step", [one], [(window()[0][:1], window()[1])],
             [console()], 1),
            ("two cases with one answer, each road's results its own", [star, cross], both,
             [console(case=star, shows="6"), console(case=cross, shows="6", index=1)], 0),
            ("...and the first case's console result given for both", [star, cross], both,
             [console(case=star, shows="6"), console(case=star, shows="6")], 1),
            ("...and the two console results the wrong way round", [star, cross], both,
             [console(case=cross, shows="6", index=1), console(case=star, shows="6")], 2),
            ("...and the window's the wrong way round", [star, cross], both[::-1],
             [console(case=star, shows="6"), console(case=cross, shows="6", index=1)], 2),
            ("a console result that does not say whose it is", [one], [window()],
             [Stepped([Seen("2", "1+1 =", 9, 0, 0)], CFinal(mine, 2), [])], 1)):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            differ = compare_stepped(Gen, cases, w, c)[0]
        ok = differ == want
        bad += not ok
        print(f"self-test: stepped: {what} -> {differ} differ"
              f"{'' if ok else f'  WRONG, want {want}: ' + out.getvalue().strip()}")

    # the same 24 lines written again, and 24 against 48
    again = [f"line {k}" for k in range(22)] + mine
    for what, w, c, want in (
            ("24 lines on both roads, the ones the tape held already",
             [window(added=again, lines=24)], [console(tape=again, added=24)], 0),
            ("24 lines in the window and 48 on the console, the last 24 the same",
             [window(added=again, lines=24)], [console(tape=again, added=48)], 1),
            ("48 on both", [window(added=again, lines=48)], [console(tape=again, added=48)], 0),
            ("none in the window and 24 on the console",
             [window(added=[], lines=0)], [console(tape=again, added=24)], 1)):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            differ = compare_stepped(Gen, [one], w, c)[0]
        ok = differ == want
        bad += not ok
        print(f"self-test: stepped: {what} -> {differ} differ"
              f"{'' if ok else f'  WRONG, want {want}: ' + out.getvalue().strip()}")

    # The window's count of a case's tape lines, on a stand-in calculator whose
    # "=" writes two lines: `Esc Esc 1+1=` twelve times is 24 lines, the first
    # time and the second, when they are the lines the tape already holds.
    class Tape:
        display, expr, digits, beeps = "2", "1+1 =", 9, 0

        def __init__(self):
            self.head, self.lines, self.err = 0, [], 0

        def key(self, ch, cmd=False, expect=None):
            if ch == "=":
                for line in ("1+1 =", "= 2"):
                    self.lines = (self.lines + [line])[-24:]
                    self.head = (self.head + 1) % 24

        def run(self, script, stop_on_error=False):
            for ch in script:
                self.key(ch)

        def word(self, name):
            return {"TapeHead": self.head, "ErrFlag": self.err}.get(name, 0)

        def tape(self):
            return list(self.lines)

        def invariants(self):
            return []
    g = Tape()
    twelve = [Step(ESC + ESC + "1+1=") for _ in range(12)]
    counted = []
    for _ in range(2):
        tape = WindowTape(g)
        for st in twelve:
            type_step(g, st, not_ours="declined", each=tape.seen)
        final = WindowFinal(g, True, tape.lines, 0, twelve)
        counted.append((final.lines, len(final.added), final.added[-2:]))
    ok = counted == [(24, 24, ["1+1 =", "= 2"])] * 2
    bad += not ok
    print("self-test: window tape: 24 lines written twice over are 24 each time"
          f"{'' if ok else f'  WRONG: {counted}'}")
    tape = WindowTape(g)
    for st in twelve + twelve:
        type_step(g, st, not_ours="declined", each=tape.seen)
    quiet = WindowTape(g)
    type_step(g, Step(ESC + ESC + "1+1"), not_ours="declined", each=quiet.seen)
    ok = (tape.lines, quiet.lines) == (48, 0)
    bad += not ok
    print("self-test: window tape: 48 lines are 48, and none is none"
          f"{'' if ok else f'  WRONG: {tape.lines}, {quiet.lines}'}")

    # the window is typed a dead key as one it must decline, and every other as one
    # it must take
    class Keys:
        def __init__(self):
            self.sent, self.err = [], 0

        def run(self, script, stop_on_error=False):
            self.sent += [(ch, "taken") for ch in script]

        def key(self, ch, cmd=False, expect="taken"):
            self.sent.append((ch, expect))

        def word(self, name):
            return self.err
    g = Keys()
    type_step(g, Step("4e7=", prefix=ESC, stop_on_error=True, dead="e"), not_ours="declined")
    want = [(ESC, "taken"), ("4", "taken"), ("e", "declined"), ("7", "taken"), ("=", "taken")]
    g2 = Keys()
    type_step(g2, Step("4e7=", prefix=ESC, stop_on_error=True), not_ours="declined")
    ok = g.sent == want and g2.sent == [(ch, "taken") for ch, _ in want]
    bad += not ok
    print("self-test: stepped: a key the case calls dead is typed as one the window must decline"
          f"{'' if ok else f'  WRONG: {g.sent}'}")
    return 1 if bad else 0


def classic_window(g, cases):
    """Classic in the window: the display after every key of every
    sequence.  -> (results, why the window died or None).  As in
    window_side, the machine's state is read after each sequence's last
    key (g.crash_state), and no key is sent to ask."""
    gui = []
    try:
        g.reset("Classic")
        dead = g.crash_state()
        if dead:
            return gui, f"in the set-up: {dead}"
        for s in cases:
            steps = []
            for ch in ESC + s:
                g.key(ch, expect=None)        # (a key Classic hasn't is left to the system)
                steps.append(g.display)
            dead = g.crash_state()            # (after the last key sent, whatever it was)
            if dead:
                return gui, f"after sequence #{len(gui)} {s!r}: {dead}"
            gui.append(steps[1:])
    except WINDOW_DEAD as e:
        return gui, f"in sequence #{len(gui)} {cases[len(gui)]!r}: {type(e).__name__}: {e}"
    return gui, None


def classic(seed, n):
    import classic_ref
    from common import Calc
    cases = classic_ref.classic_cases(seed, n)
    g = Calc()
    try:
        t0 = time.monotonic()
        gui, dead = classic_window(g, cases)
        gui_secs = time.monotonic() - t0
    finally:
        g.close()
    if dead:
        print(f"WINDOW HALTED {dead}")
        print(f"{len(cases)} sequences, {len(gui)} finished in the window before it halted")
        return 1
    keys = sum(map(len, cases))
    print(f"window:  {len(cases)} sequences, {keys} keys in {gui_secs:.1f} s", flush=True)
    c = ConsoleCalc()
    try:
        c.reset("Classic")                    # (raises VectorFailed on a crash)
        t0 = time.monotonic()
        res = c.run(cases, prefix=ESC, steps=True)
        con_secs = time.monotonic() - t0
    except VectorFailed as e:
        print(f"SETUP FAILED on the console: {e}")
        return 1
    finally:
        c.close()
    print(f"console: the same in {con_secs:.2f} s", flush=True)
    diff = crashed = 0
    for i, (s, a, r) in enumerate(zip(cases, gui, res)):
        if r.crashed or r.cut:                # (a failure whatever the displays say)
            crashed += 1
            print(f"CRASH  #{i} {s!r}: the console {'crashed' if r.crashed else 'output was cut short'}")
        if a != r.steps or a != classic_ref.steps(s):
            diff += 1
            print(f"DIFFER #{i} {s!r}: window {a!r}, console {r.steps!r}, model {classic_ref.steps(s)!r}")
    print(f"Classic: {len(cases)} sequences, {keys} displays compared (window, console, model), "
          f"{diff} sequence(s) differ, {crashed} crashed or cut short on the console")
    return 1 if diff or crashed else 0


def crashtest():
    """Calc.crash_state on the real machine: the NDA's run action is
    overwritten with BRK, then (on a fresh machine) with STP, after
    1+1= has been acknowledged.  A healthy machine must read as
    healthy, a dead one as dead, and the display must still read 2,
    which is why the display can't be asked.  -> failures."""
    from common import Calc
    bad = 0
    for name, code in (("BRK", b"\0\0"), ("STP", b"\xdb")):
        g = Calc()
        try:
            g.reset("Basic")
            g.run("1+1=")
            before = [g.crash_state() for _ in range(5)]
            g.emu.memory.write(g.syms.addr("DoRun"), code)
            time.sleep(1.0)
            after, shown = g.crash_state(), g.display
        finally:
            g.close()
        ok = not any(before) and after is not None and shown == "2"
        bad += not ok
        print(f"crash test: {name} at the run action after 1+1=: healthy before "
              f"({'yes' if not any(before) else before}); after, the display reads {shown!r} and the state is "
              f"{after!r}{'' if ok else '  WRONG'}", flush=True)
    return 1 if bad else 0


class WindowTape:
    """The tape lines a case adds in the window, counted as the console
    target counts them (test/calctest.aii, CVTapeAfter): key by key,
    by how far the tape's head moved, round its 24 lines.  `seen()` is
    called after every key and click.

    So a case that writes 24 lines, or 48, has 24, or 48, whatever the
    tape held before (the same 24 lines, say).  Counted by the case,
    from the head before it and after, 24 was none, and was told from
    none by what the tape held: which it could not be when the lines
    were the ones already there.  (The case: `Esc Esc 1+1=` twelve
    times, twice.)

    What it cannot see: one key that adds 24 lines or more reads as 24
    fewer.  The console target tells that key's 24 from none by the
    tape's next slot, so the two roads then differ, and that is
    reported as a difference; no key of a sound calculator adds more
    than two lines, so a sound calculator is never failed by it."""

    def __init__(self, g, ring=24):
        self.g, self.ring, self.lines = g, ring, 0
        self.head = g.word("TapeHead")

    def seen(self):
        head = self.g.word("TapeHead")
        self.lines += (head - self.head) % self.ring
        self.head = head


class WindowFinal:
    """The end of a case in the window, as a generator's judge wants it.
    `lines`: how many tape lines the case itself wrote (WindowTape);
    `added`: those lines, the last 24 if there were more; `tape()` is
    `added`, as test_fuzz.Final's is.  `index` and `steps`: which case
    it is the end of."""

    def __init__(self, g, with_tape, lines=0, index=None, steps=None):
        from harness.calctest import tape_tail
        self.display, self.expr, self.digits = g.display, g.expr, g.digits
        self.lines, self.added = 0, []
        if with_tape:
            self.lines, self.added = lines, tape_tail(g.tape(), lines)
        self.tape = lambda: self.added
        self.bad = g.invariants()
        self.index, self.steps = index, steps

    def is_of(self, index, steps) -> bool:
        return self.index == index and self.steps is not None and len(self.steps) == len(steps) \
            and all(a.same_keys(b) for a, b in zip(self.steps, steps))


def type_step(g, st, not_ours=None, each=None):
    """One Step through the window: its prefix, then its script, as
    tests/common.Calc.run sends them, with one difference.  Calc.run
    holds every typed key to "the calculator took it" (EV_KEY); a key
    the step says is dead is held to the opposite, "left to the system"
    (EV_NOT_OURS).  (Basic's dead "e" in `-k basic
    --seed 7 --n 541` was typed as a key that must be taken, and the
    window road stopped there and called it a halt.)

    `each`: called after every key and click (WindowTape.seen).  The
    keys are then sent one at a time, which is what Calc.run does with
    a script anyway."""
    from harness.calctest import Step
    if not_ours is None:
        from common import EV_NOT_OURS as not_ours
    if each is None and not st.dead:
        g.run(st.prefix)
        g.run(st.script, stop_on_error=st.stop_on_error)
        return
    if each is None:
        g.run(st.prefix)
    else:
        _type_keys(g, Step(st.prefix).keys(), False, not_ours, each)
    _type_keys(g, Step(st.script, dead=st.dead).keys(), st.stop_on_error, not_ours, each)


def _type_keys(g, keys, stop_on_error, not_ours, each):
    for ch, how, dead in keys:
        if stop_on_error and g.word("ErrFlag"):
            return                                # (as Calc.run: the next key would start over)
        if ch is None:
            g.run(how)                            # a click or a pick, as written
        elif dead:
            g.key(ch, expect=not_ours)
        else:
            g.key(ch, how)
        if each is not None:
            each()


def window_stepped(g, gen, cases):
    """A generator's cases through the window `g`: every step's keys
    and clicks as tests/common.Calc.run sends them, and a look after
    each.  -> ([(the Seen of each step, the WindowFinal)], why the
    window died or None)."""
    from harness.calctest import Seen
    out, case = [], None
    try:
        g.reset(gen.mode, rpn=gen.rpn)
        if gen.tape:
            g.key("t", cmd=True)
        if gen.keys:
            g.run(gen.keys)
        dead = g.crash_state()
        if dead:
            return out, f"in the set-up: {dead}"
        for i, case in enumerate(cases):
            # (before its first key: the beeps so far, and where the tape stands)
            tape = WindowTape(g) if gen.tape else None
            seen = [Seen(g.display, g.expr, g.digits, g.word("ErrFlag"), g.beeps)]
            for st in case.steps:
                type_step(g, st, each=tape.seen if tape else None)
                seen.append(Seen(g.display, g.expr, g.digits, g.word("ErrFlag"), g.beeps))
            final = WindowFinal(g, gen.tape, tape.lines if tape else 0, i, case.steps)
            dead = g.crash_state()
            if dead:
                return out, f"after {case.name} {case.keys!r}: {dead}"
            out.append((seen, final))
    except WINDOW_DEAD as e:
        where = "in the set-up" if case is None else f"in {case.name} {case.keys!r}"
        return out, f"{where}: {type(e).__name__}: {e}"
    return out, None


def compare_stepped(gen, cases, window, console):
    """-> (cases that differ, cases the console could not judge, cases
    the generator's judge fails by the window, by the console).

    `window`: [(the Seen before the case's first key and after each
    step, the WindowFinal)] for each case; `console`: a Stepped for
    each.  A case either road has no result for is a case that
    differs: nothing is compared by leaving it out.  And a result is
    compared with its own case: each road's result says which case it
    is of (its place and its keys), and one that is another's is a
    case that differs, however well what it shows agrees.  Every
    step's beeps are compared, the first's included (the window counts
    from its own look before the first key, the console from the
    case's start; either counter may go round), and the tape lines
    compared are the ones the case wrote, and how many: each road
    counts them key by key, so the two numbers are compared as they
    are, and no two different numbers are called the same."""
    from test_fuzz import Final, judged
    from harness.calctest import beeps_between
    differ = unfit = bad_w = bad_c = 0
    for what, results in (("window", window), ("console", console)):
        if len(results) != len(cases):
            print(f"DIFFER {gen.name}: {len(cases)} cases, and the {what} has results for "
                  f"{len(results)}")
            differ += abs(len(cases) - len(results))
    for i, (case, (seen, final), got) in enumerate(zip(cases, window, console)):
        before, seen = seen[0], seen[1:]
        whose = [road for road, mine in (("window", final.is_of(i, case.steps)),
                                         ("console", got.is_of(i, case.steps))) if not mine]
        if whose:
            differ += 1
            print(f"DIFFER {case.name} {case.keys!r}: the result from the "
                  f"{' and the '.join(whose)} is not this case's")
            continue
        if len(seen) != len(case.steps) or (not got.why and len(got.steps) != len(case.steps)):
            differ += 1
            print(f"DIFFER {case.name} {case.keys!r}: {len(case.steps)} step(s); the window "
                  f"was looked at after {len(seen)}, the console after {len(got.steps)}")
            continue
        ok_w, why_w, _, _ = case.judge(seen, final)
        ok_c, why_c, _, _ = judged(case, got)
        bad_w += not ok_w
        bad_c += not ok_c
        if got.why:
            unfit += 1
            print(f"CRASH  {case.name} {case.keys!r}: the console: {'; '.join(got.why)}")
            continue
        diffs = []
        for k, (a, b) in enumerate(zip(seen, got.steps)):
            if a.same() != b.same():
                diffs.append(f"step {k}: window {a!r}, console {b!r}")
        in_window = beeps_between([before.beeps] + [s.beeps for s in seen])
        for k, (da, db) in enumerate(zip(in_window, got.beeps())):
            if da != db:
                diffs.append(f"step {k}: {da} beep(s) in the window, {db} on the console")
        # (the counts as they are, each road's counted key by key: 24 is not 48,
        # and neither is none)
        if gen.tape and (final.added != got.tape_added() or final.lines != got.lines):
            diffs.append(f"tape: the case wrote {final.lines} line(s) in the window "
                         f"({final.added[-2:]!r} the last), {got.lines} on the console "
                         f"({got.tape_added()[-2:]!r})")
        if ok_w != ok_c:
            diffs.append(f"judged {'right' if ok_w else 'WRONG'} by the window ({'; '.join(why_w)}), "
                         f"{'right' if ok_c else 'WRONG'} by the console ({'; '.join(why_c)})")
        if diffs:
            differ += 1
            print(f"DIFFER {case.name} {case.keys!r}: " + "; ".join(diffs))
    return differ, unfit, bad_w, bad_c


def stepped(name, seed, n, json_out=""):
    """One of test_fuzz's generators (or, for "math", test_math's two
    tables) down both roads.  -> exit status."""
    import json
    from test_fuzz import GENERATORS
    from harness.calctest import run_stepped
    if name == "math":
        from test_math import generators
        gens = generators()
    elif name in GENERATORS:
        gens = [GENERATORS[name]]
    else:
        print(f"no generator {name!r}: {', '.join(GENERATORS)}, math", file=sys.stderr)
        return 2
    from common import Calc
    todo = [(gen, gen.make(seed, n)) for gen in gens]
    t0 = time.monotonic()
    g = Calc()
    gui_boot = time.monotonic() - t0
    windows = []
    try:
        for gen, cases in todo:
            t0 = time.monotonic()
            window, dead = window_stepped(g, gen, cases)
            if dead:
                print(f"WINDOW HALTED {dead}")
                print(f"{gen.name}: {len(cases)} cases, {len(window)} finished in the window before it halted")
                return 1
            windows.append((window, time.monotonic() - t0))
        use_dyn = g.word("UseDyn")
        dyntab = g.emu.memory.read(g.syms.addr("DynTab"), 96 * 4)
        if use_dyn:
            WIDTHS.write_bytes(dyntab)
    finally:
        g.close()
    status, report = 0, []
    for (gen, cases), (window, gui_secs) in zip(todo, windows):
        steps = sum(len(c.steps) for c in cases)
        print(f"window:  {gen.name}: {len(cases)} cases ({steps} steps) in {gui_secs:.1f} s, "
              f"{1000 * gui_secs / max(1, len(cases)):.0f} ms each (desktop up and NDA open after "
              f"{gui_boot:.1f} s)", flush=True)
        stats = {}
        try:
            console = run_stepped([c.steps for c in cases], mode=gen.mode, rpn=gen.rpn, tape=gen.tape,
                                  keys=gen.keys, widths=dyntab if use_dyn else None, stats=stats,
                                  max_out=getattr(gen, "max_out", 1536))
        except VectorFailed as e:
            print(f"SETUP FAILED on the console: {e}")
            return 1
        print(f"console: {gen.name}: {len(cases)} cases in {stats['seconds']:.2f} s, "
              f"{1000 * stats['seconds'] / max(1, len(cases)):.2f} ms each ({stats['batches']} batch(es), "
              f"the boot included); display font widths "
              f"{'from the NDA' if use_dyn else 'built in (the NDA had no Font Manager)'}", flush=True)
        differ, unfit, bad_w, bad_c = compare_stepped(gen, cases, window, console)
        print(f"{gen.name} seed {seed}: {len(cases)} cases, {steps} steps: {differ} differ, {unfit} crashed, "
              f"hung or cut short on the console; judged wrong: {bad_w} by the window, {bad_c} by the console")
        report.append({
            "generator": gen.name, "seed": seed, "asked": n, "cases": len(cases), "steps": steps,
            "differ": differ, "unfit": unfit, "wrong_window": bad_w, "wrong_console": bad_c,
            "window_seconds": round(gui_secs, 1), "console_seconds": round(stats["seconds"], 2),
            "rows": [[c.name, c.keys, [list(s.same()) for s in seen[1:]],
                      [list(s.same()) for s in got.steps]]
                     for c, (seen, _), got in zip(cases, window, console)]})
        status |= bool(differ or unfit or bad_w or bad_c)
    if json_out:
        Path(json_out).write_text(json.dumps(report[0] if len(report) == 1 else report))
    return status


def main():
    if "--selftest" in sys.argv:
        return selftest()
    if "--crashtest" in sys.argv:
        return crashtest()
    arg = lambda name, default: (sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default)
    seed, n = int(arg("--seed", 1)), int(arg("--n", 200))
    if "-k" in sys.argv:
        return stepped(arg("-k", ""), seed, n, arg("--json", ""))
    if "--classic" in sys.argv and "Classic" not in MODES:
        print("Classic is not on this branch: --classic needs classic/apple-mode", file=sys.stderr)
        return 2
    if "--classic" in sys.argv:
        return classic(seed, n)
    also = [int(x) for x in arg("--also", "").split(",") if x]
    cases = basic_cases(seed, max([n] + [i + 1 for i in also]))
    picked = list(range(n)) + [i for i in also if i >= n]
    scripts = [cases[i][0] + "=" for i in picked]

    from common import Calc
    t0 = time.monotonic()
    g = Calc()
    gui_boot = time.monotonic() - t0
    try:
        rc, gui, gui_secs = window_verdict(g, picked, scripts)
        if rc:
            return rc                             # (nothing to compare the console with)
        use_dyn = g.word("UseDyn")
        dyntab = g.emu.memory.read(g.syms.addr("DynTab"), 96 * 4)
        if use_dyn:
            WIDTHS.write_bytes(dyntab)            # (test_console.py uses them from now on)
    finally:
        g.close()
    print(f"window:  {len(scripts)} cases in {gui_secs:.1f} s, {1000 * gui_secs / len(scripts):.0f} ms each "
          f"(desktop up and NDA open after {gui_boot:.1f} s)", flush=True)

    c = ConsoleCalc()
    try:
        boot = c.run_.boot_seconds
        rc = console_verdict(c, picked, scripts, gui, dyntab if use_dyn else None,
                             f"runner ready after {boot:.1f} s")
    finally:
        c.close()
    return rc


if __name__ == "__main__":
    sys.exit(main())
