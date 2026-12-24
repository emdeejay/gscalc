"""calctest.py -- the Calculator's side of the console test target:
what gstest (https://github.com/emdeejay/gstest, which knows
nothing of the Calculator) needs told.

    calc = ConsoleCalc()                  # boots build/calctest.po
    r = calc.run(["2+3*4="])[0]           # scripts, as tests/common.Calc.run takes
    r.display, r.expr, r.word("ErrFlag")

A script becomes a key vector for CalcTest's callback (test/calctest.aii):
typed characters go through the NDA's own key map, {label} presses the
button of that name by its action code, CMD holds Command for the next
key.  After every vector the runner copies out the state named in
PROBES, so results are read without another trip to the emulator.

A case of several steps (type a number; press a function; roll the
stack and look again) is one vector too, with a snapshot after each
step:

    table = [[Step("2\r3\r4*+"), Step(")"), Step(")")], ...]
    for got in run_stepped(table, mode="Scientific", rpn=True, shards=4):
        got.steps[0].display, got.final.word("VSP"), got.why

run_stepped is gstest's data-driven batch API (gstest.batch) with the
Calculator's set-up: every machine is put in the same state before its
first case, each case starts by clearing, and so the table can be
dealt out to several machines and comes back the same.
"""
from __future__ import annotations

import os
import re
import struct
import time
from pathlib import Path
from typing import Iterable, Optional

from .gstestdep import need_gstest, GstestProblem


def _gstest():
    """The gstest package, wanted only when a machine is: this module
    imports without it, so that what needs no machine (encoding, the
    stand-in below, tests/fidelity.py --selftest) needs no gstest."""
    try:
        return need_gstest()
    except GstestProblem as e:
        raise SystemExit(f"the console tests need gstest: {e}") from e


def launch(*args, **kw):
    return _gstest().launch(*args, **kw)


def Runner(*args, **kw):
    return _gstest().Runner(*args, **kw)

ROOT = Path(__file__).resolve().parent.parent
IMAGE = ROOT / "build" / "calctest.po"
MAP = ROOT / "build" / "calctest.map"
# The display font's glyph widths as the NDA measured them (its DynTab),
# saved by tests/fidelity.py.  Not in the repository: they are a font's.
WIDTHS = ROOT / "build" / "dyntab.bin"

CMD, STOP_AT_ERROR = "\x11", "\x12"
SNAPSHOT, QUIET = b"\x13", b"\x14"     # test/calctest.aii: a step ends; nothing at "="
SNAP_TAIL = 22                         # a snapshot's fixed part: DispN, ErrFlag, the beeps
#                                        since the vector began, XReg, CVLines, CVDead, CVKeys
DEAD_KEPT = 16                         # CVDeadKeys: the first so many declined keys
TAPE_LINES = 24                        # the tape is a ring of this many lines (fmt.aii)
EVERY_KEY = "\x15"                     # test/calctest.aii: the display after every key (Classic)
TOKEN = re.compile(r"\{([^}]*)\}|(.)", re.S)
MODES = ("Basic", "Scientific", "Programmer", "Classic")
K_MODE = {"Basic": 96, "Scientific": 97, "Programmer": 98, "Classic": 104}     # equates.aii kModeBasic..

# state copied out after every vector: label -> bytes
WORDS = ("Mode", "Base", "DispN", "DispClip", "ErrFlag", "Entering", "JustOp", "EqDone", "RPNOn",
         "SepOn", "TapeOn", "Second", "RadMode", "MemFlag", "HaveX", "Closed", "WasClosed",
         "PctFlag", "PctPend", "InEquals", "NoSep", "VSP", "OSP", "PPSP", "ExprLen", "OperLen",
         "EntLen", "EntExpLen", "TapeHead", "TapeCount", "BeepN", "UseDyn", "CVDead", "CVKeys",
         "CVLines", "CVBeep0")
PROBES = ([("DispStr", 48), ("ExprBuf", 162), ("XReg", 10), ("CVDeadKeys", DEAD_KEPT)]
          + [(w, 2) for w in WORDS])
TAPE = ("TapeBuf", 24 * 32)


class Result:
    def __init__(self, vr, names, tape, steps=False):
        self.crashed, self.cut, self.failures = vr.crashed, vr.truncated, vr.failures
        self._p = dict(zip(names, vr.probes))
        parts = vr.data.split(b"\0")
        if steps:
            # the display after every key of the script
            self.steps = [p.decode("mac_roman") for p in parts[:-1]]
            self.equals = []
        else:
            # after every "=": the display, then the expression line
            self.equals = [(parts[i].decode("mac_roman"), parts[i + 1].decode("mac_roman"))
                           for i in range(0, len(parts) - 1, 2)]
        self._tape = tape

    def _cstr(self, name):
        return self._p[name].split(b"\0", 1)[0].decode("mac_roman")

    @property
    def display(self):
        return self._cstr("DispStr")

    @property
    def expr(self):
        return self._cstr("ExprBuf")

    def word(self, name):
        return int.from_bytes(self._p[name], "little")

    def raw(self, name):
        return self._p[name]

    @property
    def digits(self):
        """Significant digits the display had room for."""
        return self.word("DispN") or (9 if self.word("Mode") == 0 else 16)

    @property
    def dead(self):
        """Keys of the vector the calculator's key map declined
        (test/calctest.aii's CVDead): typed, and nothing done."""
        return self.word("CVDead")

    @property
    def declined(self):
        """Which keys those were, in order: [(character, Command
        held?)], the first DEAD_KEPT of them."""
        return declined_keys(self._p["CVDeadKeys"], self.dead)

    @property
    def typed(self):
        """Keys of the vector that were typed (CVKeys): all of them,
        unless an error with stop_on_error skipped the rest."""
        return self.word("CVKeys")

    @property
    def lines(self):
        """Tape lines the vector added (CVLines): counted in the
        machine, key by key, so 24 or more is that many and not the
        remainder of a turn of the tape."""
        return self.word("CVLines")

    def tape(self):
        """All the tape holds, oldest first: the vector's own lines and
        whatever was there before."""
        if not self._tape:
            raise ValueError("run(..., tape=True) to have the tape copied out")
        head, count, buf = self.word("TapeHead"), self.word("TapeCount"), self._p["TapeBuf"]
        return [buf[32 * ((head - count + i) % 24):][:32].split(b"\0")[0].decode("mac_roman")
                for i in range(count)]

    def tape_new(self):
        """The tape lines this vector added, oldest first: [] if it
        added none, whatever an earlier vector left there.  (The last
        24 of them, if it added more: the tape holds no more, and
        `lines` says how many there were.)"""
        return tape_tail(self.tape(), self.lines)


def declined_keys(raw: bytes, count: int) -> list:
    """CVDeadKeys and CVDead -> [(character, Command held?)]"""
    return [(chr(b & 0x7F), bool(b & 0x80)) for b in raw[:min(count, DEAD_KEPT)]]


class Step:
    """One step of a case: `prefix` is typed, then `script`, and then
    the calculator is looked at.  With `stop_on_error`, an error in
    `script` ends the step there (as tests/common.Calc.run has it); the
    prefix is typed whatever happens.

    `dead`: the typed characters of `script` that the calculator is
    meant not to take in the mode the step runs in ("e" in Basic).
    Every other key must be taken: one the key map declines, and the
    case did not say would be, fails the case (run_stepped)."""

    def __init__(self, script: str, prefix: str = "", stop_on_error: bool = False,
                 dead: str = ""):
        self.script, self.prefix, self.stop_on_error = script, prefix, stop_on_error
        self.dead = dead

    def keys(self):
        """[(character, Command held?, meant to be dead?)] for the keys
        the step types, prefix first; a click or a pick is (None,
        "{...}" as written, False)."""
        out = []
        for text, dead in ((self.prefix, ""), (self.script, self.dead)):
            held = False
            for click, ch in TOKEN.findall(text):
                if click:
                    out.append((None, "{" + click + "}", False))
                elif ch == CMD:
                    held = True
                else:
                    out.append((ch, held, not held and ch in dead))
                    held = False
        return out

    def dead_keys(self) -> int:
        """How many of its keys are meant to be dead."""
        return sum(dead for _, _, dead in self.keys())

    def same_keys(self, other) -> bool:
        return (self.prefix, self.script, self.stop_on_error, self.dead) == \
            (other.prefix, other.script, other.stop_on_error, other.dead)

    def __repr__(self):
        return f"Step({self.prefix + self.script!r}{', stop' if self.stop_on_error else ''})"


class Seen:
    """What a look at the calculator finds after a step, by either
    road: the window (tests/fidelity.py) or a snapshot.

    beeps   a count of beeps: since the case began, in a snapshot; the
            window's own running count, in the window (a 16-bit
            counter either way: differences are taken round it)
    lines, dead, keys
            from a snapshot: tape lines added, keys declined and keys
            typed since the case began"""
    __slots__ = ("display", "expr", "digits", "err", "beeps", "xreg", "lines", "dead", "keys")

    def __init__(self, display, expr, digits, err, beeps, xreg=b"", lines=0, dead=0, keys=0):
        self.display, self.expr, self.digits = display, expr, digits
        self.err, self.beeps, self.xreg = err, beeps, xreg
        self.lines, self.dead, self.keys = lines, dead, keys

    def same(self):
        """What must be identical through the window and the console
        (the count of beeps is each machine's own: its steps are
        compared, by the caller)."""
        return (self.display, self.expr, self.digits, self.err)

    def __repr__(self):
        return f"Seen({self.display!r}, {self.expr!r}, {self.digits} digits, err={self.err})"


def beeps_between(counts) -> list:
    """A 16-bit count of beeps at each of several moments -> how many
    there were between each and the next (the counter goes round:
    65535, then 0, is one beep)."""
    return [(b - a) & 0xFFFF for a, b in zip(counts, counts[1:])]


def parse_snapshots(data: bytes, mode: int) -> list:
    """A quiet vector's output -> [Seen], one for each snapshot in it.
    Raises ValueError if it is not a whole number of snapshots."""
    out, at = [], 0
    while at < len(data):
        try:
            d_end = data.index(b"\0", at)
            e_end = data.index(b"\0", d_end + 1)
        except ValueError:
            raise ValueError(f"a snapshot cut off at byte {at} of {len(data)}") from None
        tail = data[e_end + 1:e_end + 1 + SNAP_TAIL]
        if len(tail) != SNAP_TAIL:
            raise ValueError(f"a snapshot cut off at byte {at} of {len(data)}")
        disp_n, err, beeps = struct.unpack_from("<3H", tail)
        lines, dead, keys = struct.unpack_from("<3H", tail, 16)
        out.append(Seen(data[at:d_end].decode("mac_roman"), data[d_end + 1:e_end].decode("mac_roman"),
                        disp_n or (9 if mode == 0 else 16), err, beeps, tail[6:16],
                        lines, dead, keys))
        at = e_end + 1 + SNAP_TAIL
    return out


class Stepped:
    """One case's results: `steps` is a Seen for each of its steps,
    `final` the Result after the last (every probed word, the tape if
    asked for), and `why` what makes them unfit to be judged at all (a
    crash, a hang, output cut short, a failed assertion, a key the
    calculator declined or took that the case did not say it would): []
    if nothing does.

    `index` and `case`: which case of the table these are the results
    of (its place, and its list of Steps: the object the table had).
    A caller that pairs results with cases checks them (`is_of`).

    Everything a snapshot counts is counted from the case's first key
    (test/calctest.aii), so what a case did (`beeps`, `tape_added`) is
    the same on whichever machine it ran, after whatever cases, and so
    is the size of its output."""

    def __init__(self, steps, final, why, shard=0, hang=None, index=None, case=None,
                 wrote=None):
        self.steps, self.final, self.why, self.shard, self.hang = steps, final, why, shard, hang
        self.index, self.case = index, case
        self.wrote = wrote              # bytes of output the case's vector wrote (None: unknown)

    def is_of(self, index, steps) -> bool:
        """Are these the results of case `index` of the table, whose
        steps are `steps`?"""
        return (self.index == index and self.case is not None and len(self.case) == len(steps)
                and all(a.same_keys(b) for a, b in zip(self.case, steps)))

    def beeps(self):
        """Beeps made in each step, the first included."""
        return beeps_between([0] + [s.beeps for s in self.steps])

    @property
    def lines(self):
        """Tape lines the case added: 24 or more is that many."""
        if self.final is None:
            raise ValueError("the case has no final state")
        return self.final.lines

    def tape_added(self):
        """The tape lines this case wrote, oldest first: [] if it wrote
        none, whatever an earlier case left there.  (The last 24, if it
        wrote more: `lines` says how many.)"""
        if self.final is None:
            raise ValueError("the case has no final state")
        return self.final.tape_new()


def tape_tail(lines, n):
    """The last `n` lines of a tape (all it holds, if `n` is more)."""
    return list(lines[-n:]) if n else []


class VectorFailed(AssertionError):
    """A vector crashed, or wrote more than there was room for: nothing
    it left behind can be trusted, however right it looks."""


class ConsoleCalc:
    def __init__(self, image=IMAGE, symbols=MAP, speed: Optional[str] = None, *,
                 gs2_bin: Optional[str] = None, backend: Optional[str] = None,
                 extra_args: Iterable[str] = (), machine: str = "rom03",
                 breakpoints: Optional[bool] = None, headless: Optional[bool] = None):
        """Boot `image` (the console test disk) and find the runner.

        speed        the emulator's speed (default $GSTEST_SPEED, else
                     $GS2_SPEED, else "fast")
        gs2_bin      the GSSquared binary for this machine, as
                     harness/emu.py's Emu takes it (default: $GS2_BIN).
                     It is handed to gstest.launch as `binary`; the
                     environment is not touched, so two machines
                     started at once each get their own.
        backend      which emulator, over $GSTEST_BACKEND
        extra_args   more arguments for the emulator's command line
                     (["-s"]: GSSquared's sleep mode)
        machine, breakpoints, headless
                     gstest.launch's own

        These are all there is: anything else is refused here, by
        name, and not passed on to fail inside gstest."""
        speed = speed or os.environ.get("GSTEST_SPEED") or os.environ.get("GS2_SPEED") or "fast"
        self.box = launch(str(image), speed=speed, machine=machine, breakpoints=breakpoints,
                          headless=headless, name="Calculator console tests",
                          backend=backend, binary=gs2_bin, extra_args=list(extra_args))
        try:
            self.run_ = Runner(self.box, str(symbols))
            self.run_.boot()
        except Exception:
            self.box.close()
            raise
        self.addr = self.run_.addr
        self._labels = None

    @classmethod
    def on(cls, runner):
        """A ConsoleCalc for a machine that is already booted: `runner`
        is its gstest Runner.  (What gstest.batch and gstest.shard hand
        to a set-up function.)"""
        c = cls.__new__(cls)
        c.box, c.run_, c.addr, c._labels = runner.box, runner, runner.addr, None
        return c

    def close(self):
        self.box.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ---- memory (the machine is stopped between batches) -------------------
    def word(self, name):
        return self.box.word(self.addr(name))

    def set_word(self, name, v):
        self.box.write(self.addr(name), struct.pack("<H", v))

    def use_widths(self, dyntab: bytes):
        """Fit the display by these glyph widths (the NDA's DynTab, as
        it built it from the display font) instead of the built-in
        digits': then both settle on the same text for a number that is
        a tight fit."""
        if len(dyntab) != 96 * 4:
            raise ValueError("DynTab is 96 entries of 4 bytes")
        self.box.write(self.addr("DynTab"), dyntab)
        self.set_word("UseDyn", 1)

    # ---- scripts -----------------------------------------------------------
    def labels(self) -> dict:
        """{label: action} for every button of the three keypads, both
        layers, read from the program (layout.aii is part of it)."""
        if self._labels is None:
            bank = self.addr("BtnsBasic") & 0xFF0000
            out = {}
            for t in ("BtnsBasic", "BtnsSci", "BtnsProg"):
                p = self.addr(t)
                while True:
                    w = struct.unpack("<9H", self.box.read(p, 18))
                    if w[0] == 0xFFFF:
                        break
                    for act, lbl in ((w[4], w[7]), (w[5], w[8])):
                        name = self.box.cstr(bank | lbl, 16).decode("mac_roman")
                        if out.setdefault(name, act) != act:
                            out[name] = None              # (differs by keypad: not usable by name)
                    p += 18
            self._labels = out
        return self._labels

    def encode(self, script: str, stop_on_error: bool = False) -> bytes:
        out = bytearray(STOP_AT_ERROR.encode() if stop_on_error else b"")
        for click, ch in TOKEN.findall(script):
            if click.startswith("Mode>"):
                out.append(0x80 + K_MODE[click[5:]])
            elif click.startswith(("bit:", "scrap:")):
                raise ValueError(f"{{{click}}} needs the window: not in the console target")
            elif click:
                name = click[3:] if click.startswith("fn:") else click
                act = self.labels().get(name)
                if act is None:
                    raise ValueError(f"no button {name!r} (or it differs between keypads)")
                out.append(0x80 + act)
            else:
                b = ch.encode("mac_roman")[0]
                if b >= 0x80 or b == 0:
                    raise ValueError(f"cannot type {ch!r}")
                out.append(b)
        return bytes(out)

    def encode_steps(self, steps) -> bytes:
        """A case's steps as one quiet vector: each step's keys and a
        snapshot after it.  (No snapshot before the first: what a
        snapshot counts is counted from the vector's start, and one
        taken there would be as long as the display the case before
        left, which is not the same on every machine.)"""
        out = bytearray(QUIET)
        for st in steps:
            out += self.encode(st.prefix) + self.encode(st.script, st.stop_on_error) + SNAPSHOT
        return bytes(out)

    def run(self, scripts: Iterable[str], stop_on_error: bool = False, tape: bool = False,
            prefix: str = "", timeout: float = 120, check: bool = False,
            steps: bool = False) -> list:
        """Run each script as one vector -> [Result].  `prefix` is typed
        before each (not subject to stop_on_error): "\\x1b\\x1b" clears.
        Each Result says whether its vector crashed or was cut short;
        with `check`, either raises VectorFailed instead (for set-up
        vectors, whose results nobody looks at).
        `steps`: each Result has .steps, the display after every key of
        its script (ignored keys too), and no .equals."""
        scripts = list(scripts)
        pre = self.encode(prefix) + (EVERY_KEY.encode() if steps else b"")
        vectors = [pre + self.encode(s, stop_on_error) for s in scripts]
        probes = PROBES + ([TAPE] if tape else [])
        names = [n for n, _ in probes]
        res = self.run_.run_vectors(vectors, [(self.addr(n), k) for n, k in probes],
                                    max_out=2048 if steps else 512, timeout=timeout)
        out = [Result(r, names, tape, steps) for r in res]
        if check:
            for s, r in zip(scripts, out):
                if r.crashed or r.cut:
                    raise VectorFailed(f"{s!r} {'crashed' if r.crashed else 'had its output cut short'}"
                                       + "".join(f"; {f}" for f in r.failures))
                if r.dead:
                    raise VectorFailed(f"{s!r}: {r.dead} of its keys the calculator did not take "
                                       "(the key map declined them)")
        return out

    def reset(self, mode="Basic", rpn=False):
        """A known state, as tests/common.Calc.reset leaves the NDA:
        `mode`, decimal, degrees, first layer, memory clear, separators
        on, tape off, nothing entered."""
        k = self.labels()
        keys = "\x1b\x1b"
        if self.word("Mode") == MODES.index("Classic"):
            keys += CMD + "1"           # (Classic takes none of the keys below)
        if self.word("Second") or self.word("RadMode") or self.word("MemFlag"):
            keys += CMD + "2"
            keys += "{2nd}" if self.word("Second") else ""
            keys += "{Rad}" if self.word("RadMode") else ""
            keys += "{mc}" if self.word("MemFlag") else ""
        if self.word("Base") != 10:
            keys += CMD + "3{DEC}"
        if bool(self.word("RPNOn")) != rpn:
            keys += CMD + "r"
        if not self.word("SepOn"):
            keys += CMD + ","
        if self.word("TapeOn"):
            keys += CMD + "t"
        keys += CMD + "1234"[MODES.index(mode)] + "\x1b\x1b"
        assert k
        r = self.run([keys], check=True)[0]   # (a crash can leave the right state behind)
        got = {n: r.word(n) for n in ("Mode", "Base", "RPNOn", "SepOn", "TapeOn", "Second",
                                      "RadMode", "MemFlag", "ErrFlag", "Entering", "VSP", "OSP")}
        want = {"Mode": MODES.index(mode), "Base": 10, "RPNOn": int(rpn), "SepOn": 1, "TapeOn": 0,
                "Second": 0, "RadMode": 0, "MemFlag": 0, "ErrFlag": 0, "Entering": 0, "VSP": 0,
                "OSP": 0}
        if got != want or r.display != ("0." if mode == "Classic" else "0"):
            raise AssertionError(f"reset left {got}, display {r.display!r}")
        return r


# ---- cases of several steps, on one machine or several ------------------------
def boot_runner(image=IMAGE, symbols=MAP, speed: Optional[str] = None, *,
                gs2_bin: Optional[str] = None, **kw):
    """Boot the console test disk -> its gstest Runner (the machine is
    `runner.box`).  What gstest.batch and gstest.shard call to get a
    machine; ConsoleCalc.on(runner) is the Calculator's view of it."""
    speed = speed or os.environ.get("GSTEST_SPEED") or os.environ.get("GS2_SPEED") or "fast"
    return _gstest().runner.boot(str(image), str(symbols), speed=speed, binary=gs2_bin,
                                 name="Calculator console tests", **kw)


def setup_for(mode="Basic", rpn=False, tape=False, widths: Optional[bytes] = None, keys: str = ""):
    """-> the set-up for every machine of a run: reset() to `mode`
    (and RPN), the tape on if its lines are to be checked, `keys` after
    that ("{Rad}"), the display fitted by `widths` if given.  A crash
    in any of it raises VectorFailed: nothing is run on a machine that
    did not get to its starting state."""
    def setup(runner):
        c = ConsoleCalc.on(runner)
        if widths is not None:
            c.use_widths(widths)
        c.reset(mode, rpn)
        extra = (CMD + "t" if tape else "") + keys
        if extra:
            c.run([extra], check=True)
    return setup


def dead_key_fault(steps, counts, declined) -> Optional[str]:
    """What is wrong with the keys the calculator declined in a case:
    None if they are the ones the case said would be, key for key and
    step for step.

    steps     the case's Steps
    counts    [(keys typed, keys declined)] after each step, each
              counted from the case's start (a snapshot's `keys` and
              `dead`)
    declined  [(character, Command held?)]: the declined keys, in
              order (Result.declined: the first DEAD_KEPT)

    A step's keys are all typed unless it stops at an error; then the
    ones typed are known by their number, and a dead key among them
    must have been declined whatever came after it: an error later in
    the step excuses only the keys it kept from being typed.

    CalcTest keeps the first DEAD_KEPT declined keys.  A case in which
    more were declined cannot be checked key for key, and is a fault
    for that alone, however well the count agrees: the 17th could be
    any key ("e" sixteen times, then a "q" that was taken and a "0"
    that was not, agreed by the count).  No generator's case
    declines more than a few."""
    total = counts[-1][1] if counts else 0
    if total > DEAD_KEPT or len(declined) != min(total, DEAD_KEPT):
        return (f"the calculator's key map declined {total} of the keys typed, and which they "
                f"were is known for {len(declined)} (CalcTest keeps the first {DEAD_KEPT}): "
                "the case cannot be checked key for key")
    at = typed0 = dead0 = 0
    for k, (st, (typed, dead)) in enumerate(zip(steps, counts)):
        keys = st.keys()
        n, got_n = (typed - typed0) & 0xFFFF, (dead - dead0) & 0xFFFF
        typed0, dead0 = typed, dead
        where = f"step {k}: " if len(steps) > 1 else ""
        if n > len(keys) or (n < len(keys) and not st.stop_on_error):
            return f"{where}{n} keys were typed, and the step has {len(keys)}"
        want = [(ch, held) for ch, held, is_dead in keys[:n] if is_dead]
        got = declined[at:at + got_n]
        at += got_n
        known = len(got) == got_n            # (all of them kept, to compare key by key)
        if got_n != len(want) or (known and got != want) or \
                (not known and got != want[:len(got)]):
            def show(ks):
                return ", ".join(("Command-" if held else "") + repr(ch) for ch, held in ks) \
                    or "none"
            mine = show(got) + ("" if known else f" and {got_n - len(got)} more")
            return (f"{where}the calculator's key map declined {got_n} of the keys typed "
                    f"({mine}), and the case says it declines {len(want)} ({show(want)}): "
                    + ("a key has stopped working" if got_n > len(want) else
                       "a key it calls dead was taken" if got_n < len(want) else
                       "not the key it calls dead"))
    return None


def run_stepped(table, *, mode="Basic", rpn=False, tape=False, widths: Optional[bytes] = None,
                keys: str = "", shards: int = 1, timeout: float = 60, boot=None,
                max_out: int = 1536, stats: Optional[dict] = None,
                per_batch: Optional[int] = None) -> list:
    """Run every case of `table` (each a list of Steps) -> [Stepped],
    in the table's order, whatever `shards` is.

    mode, rpn, tape, widths, keys   the state every machine starts in
                                    (setup_for)
    shards     machines to deal the cases out to
    timeout    for each case, in seconds of the machine's own time
    boot       how to get a machine (default: boot_runner)
    stats      a dict to fill in: seconds (all of it: the machines'
               boots, the set-up, the cases), batches, boots, shards
    per_batch  cases to a batch (default: gstest.batch's)

    A case whose keys the calculator did not take as the case says is
    not judged: its `why` says which it declined (Step, `dead`, for the
    ones that are meant to be)."""
    gstest = _gstest()
    from gstest import batch
    boot = boot or boot_runner
    c0 = {"calc": None}

    def setup(runner):
        setup_for(mode, rpn, tape, widths, keys)(runner)
        c0["calc"] = c0["calc"] or ConsoleCalc.on(runner)    # (any machine can encode: one program)

    # the keys are encoded by the program's own button table, so a machine is
    # needed first: the first shard's, which every case's vector is then made on
    probes = PROBES + ([TAPE] if tape else [])
    names = [n for n, _ in probes]
    t0 = time.monotonic()
    first = boot()
    try:
        enc = ConsoleCalc.on(first)
        cases = [batch.Case(str(i), enc.encode_steps(steps), data=steps)
                 for i, steps in enumerate(table)]
    except BaseException:
        first.box.close()
        raise
    spare = [first]

    def next_machine():
        return spare.pop() if spare else boot()
    try:
        more = {} if per_batch is None else {"per_batch": per_batch}
        res = batch.run_cases(next_machine, cases, probes=probes, max_out=max_out,
                              timeout=gstest.Emulated(timeout), setup=setup, shards=shards,
                              **more)
    finally:
        for r in spare:
            r.box.close()
    if stats is not None:
        stats.update(seconds=time.monotonic() - t0, batches=res.batches, boots=res.boots,
                     shards=res.shards)
    return stepped_from(table, res, names, tape)


def stepped_from(table, res, names, tape=False) -> list:
    """gstest.batch's result for the cases of `table` -> a Stepped for
    each case, in the table's order.

    Every case of the table has one, whatever came back: a case with no
    result (or two) has a Stepped that says so, and is no pass.  The
    results are placed by the index each carries, not by where they
    stand, and one that is of no case of the table is an error.  (The
    check that there were as many results as cases was made inside a
    loop over the results, and was not made when there were none.)

    A batch that never ended though its vectors had (BatchResult.hangs)
    is no case's failure, and is not a clean run either: the last case
    that batch gave a result for says so, and is not judged."""
    by_index = {}
    for r in res.results:
        if not isinstance(r.index, int) or not 0 <= r.index < len(table):
            raise AssertionError(f"gstest.batch returned a result for case {r.index!r} of a "
                                 f"table of {len(table)}")
        by_index.setdefault(r.index, []).append(r)
    out = []
    for i, steps in enumerate(table):
        mine = by_index.get(i, [])
        if len(mine) != 1:
            out.append(Stepped([], None,
                               [f"gstest.batch returned {len(mine) or 'no'} result"
                                f"{'s' if len(mine) > 1 else ''} for this case "
                                f"({len(res.results)} for the table's {len(table)})"],
                               index=i, case=steps))
            continue
        r = mine[0]
        why, seen, final = [], [], None
        if r.outcome in ("crash", "hang") or r.output is None:
            why = list(r.why) or [r.outcome]
        else:
            final = Result(r.output, names, tape)
            if r.output.truncated:
                why.append(f"its output was cut short ({r.output.wanted} bytes written)")
            why += [str(f) for f in r.output.failures]
            if not why:
                try:
                    seen = parse_snapshots(r.output.data, final.word("Mode"))
                except ValueError as e:
                    why.append(str(e))
                if not why and len(seen) != len(steps):
                    why.append(f"{len(seen)} snapshots for {len(steps)} steps")
                if not why:
                    fault = dead_key_fault(steps, [(s.keys, s.dead) for s in seen],
                                           final.declined)
                    if fault:
                        why.append(fault)
        out.append(Stepped(seen, final, why, r.shard, r.hang, i, steps,
                           None if r.output is None else r.output.wanted))
    for h in getattr(res, "hangs", ()):
        said = f"the batch this case was in never ended, though its cases had: {h.what}"
        for i in ([h.after[-1]] if h.after else range(len(out))):
            out[i].why.append(said)
    return out


# ---- a stand-in for the machine, for the tests' own tests ---------------------
def _vector_result():
    """gstest's VectorResult if gstest is here; if it is not, a class
    with the fields of it that Result reads.  The stand-in machine must
    work on a checkout with nothing installed."""
    try:
        return need_gstest().VectorResult
    except GstestProblem:
        class VectorResult:
            def __init__(self, data, probes, crashed=False, truncated=False):
                self.data, self.probes, self.crashed, self.truncated = data, probes, crashed, truncated
                self.failures = []
        return VectorResult


def fake_calc(fail=None):
    """A ConsoleCalc with no emulator behind it: every vector "runs" and
    leaves the calculator as reset() wants it, with "0" on the display.
    `fail` maps the number of a run() call (from 0) to "crash" or "cut",
    which sets that flag on the call's first vector and changes nothing
    else: what a BRK after the work is done looks like."""
    fail = fail or {}
    VectorResult = _vector_result()
    state = {"Base": 10, "SepOn": 1}

    class FakeBox:
        def word(self, addr):
            return state.get(addr, 0)

        def write(self, addr, data):
            pass

        def close(self):
            pass

    class FakeRunner:
        calls = 0

        def run_vectors(self, vectors, probes, max_out=512, timeout=120):
            how = fail.get(self.calls)
            FakeRunner.calls = self.calls + 1
            out = []
            for i, _ in enumerate(vectors):
                data = [b"0\0".ljust(n, b"\0") if name == "DispStr" else
                        state.get(name, 0).to_bytes(2, "little") if n == 2 else bytes(n)
                        for name, n in probes]
                out.append(VectorResult(b"", data, crashed=(how == "crash" and i == 0),
                                        truncated=(how == "cut" and i == 0)))
            return out

    c = ConsoleCalc.__new__(ConsoleCalc)
    c.box, c.run_, c.addr = FakeBox(), FakeRunner(), (lambda name: name)
    c._labels = {"fake": 0}
    return c


def selftest():
    """reset() and run(check=True) must not pass a crashed or cut vector.
    -> failures (strings)."""
    bad = []
    try:
        r = fake_calc().reset("Basic")
        if r.display != "0":
            bad.append(f"a clean reset showed {r.display!r}")
        fake_calc().run(["1+1="], check=True)
    except Exception as e:                    # noqa: BLE001
        bad.append(f"a clean machine: {type(e).__name__}: {e}")
    for how in ("crash", "cut"):
        try:
            fake_calc({0: how}).reset("Basic")
            bad.append(f"reset passed a vector that ended in a {how}, the state being right")
        except VectorFailed:
            pass
        try:
            fake_calc({0: how}).run(["\x11t"], check=True)
            bad.append(f"run(check=True) passed a {how}")
        except VectorFailed:
            pass
        r = fake_calc({0: how}).run(["1+1="])[0]
        if not (r.crashed or r.cut):
            bad.append(f"run() lost the {how} flag")
    # snapshots: two of them read back as written; one cut anywhere is refused
    one = (b"12\0" + b"3x4 =\0" + struct.pack("<3H", 0, 0, 7) + bytes(range(10))
           + struct.pack("<3H", 2, 0, 5))
    two = (one + b"Not a number\0\0" + struct.pack("<3H", 16, 1, 8) + bytes(10)
           + struct.pack("<3H", 26, 1, 9))
    try:
        seen = parse_snapshots(two, 0)
        got = [(s.display, s.expr, s.digits, s.err, s.beeps, s.lines, s.dead, s.keys)
               for s in seen]
        if got != [("12", "3x4 =", 9, 0, 7, 2, 0, 5),
                   ("Not a number", "", 16, 1, 8, 26, 1, 9)] or \
                seen[0].xreg != bytes(range(10)):
            bad.append(f"two snapshots read as {got}")
        if parse_snapshots(b"", 1) != []:
            bad.append("no output read as a snapshot")
    except ValueError as e:
        bad.append(f"two whole snapshots: {e}")
    for cut in (1, 4, len(one) - 1, len(one) + 3, len(two) - 1):
        try:
            parse_snapshots(two[:cut], 0)
            bad.append(f"snapshots cut at byte {cut} were read as whole")
        except ValueError:
            pass
    bad += selftest_cases()
    return bad


def selftest_cases():
    """What a case is held to besides its answer: the keys the
    calculator declined, key for key and step for step; the beeps of
    each step from the first; the tape lines that are its own; and
    whose results they are.  -> failures (strings)."""
    bad = []
    S = Seen
    plain = Step("210+4e7=", stop_on_error=True)
    basic_e = Step("210+4e7=", stop_on_error=True, dead="e")
    if (plain.dead_keys(), basic_e.dead_keys(), Step("{exp}e" + CMD + "e", dead="e").dead_keys()) \
            != (0, 1, 1):
        bad.append("dead_keys miscounts (a click, or a key with Command held, is not a typed key)")
    E, PLUS = ("e", False), ("+", False)
    div0 = Step("1e2/0=", stop_on_error=True, dead="e")            # (an error at the "=")
    early = Step("1/0=4e7", stop_on_error=True, dead="e")          # (an error before the "e")
    two = [Step("4e7", dead="e"), Step("2e3", dead="e")]
    for what, steps, counts, declined, fault in (
            ("every key taken", [plain], [(8, 0)], [], False),
            ("a key declined that the case did not expect (a key that stopped mapping)",
             [plain], [(8, 1)], [("4", False)], True),
            ("the dead key the case expects", [basic_e], [(8, 1)], [E], False),
            ("two declined where one is expected", [basic_e], [(8, 2)], [E, PLUS], True),
            ("a key called dead that was taken", [basic_e], [(8, 0)], [], True),
            # the count is right, and the key is not the one: "+" stopped mapping and
            # "e" started (the total alone would pass it)
            ("one declined, and not the key the case calls dead", [basic_e], [(8, 1)], [PLUS],
             True),
            # "e" taken as EE, and a division by zero after it.  The
            # error is at the last key: all six were typed, the "e" among them.
            ("a dead key taken, and an error later in the step", [div0], [(6, 0)], [], True),
            ("...the same with the key declined", [div0], [(6, 1)], [E], False),
            ("an error before the dead key is typed excuses it", [early], [(4, 0)], [], False),
            ("...and not a key declined that was typed", [early], [(4, 1)], [("1", False)], True),
            ("a step that does not stop at errors types every key", [Step("1/0=4e7", dead="e")],
             [(4, 0)], [], True),
            ("two steps, a dead key in each", two, [(3, 1), (6, 2)], [E, E], False),
            ("...both declined in the first step, none in the second", two, [(3, 2), (6, 2)],
             [E, ("7", False)], True),
            ("more keys typed than the step has", [plain], [(9, 0)], [], True),
            ("as many declined as are kept, all as expected",
             [Step("e" * DEAD_KEPT, dead="e")], [(16, 16)], [E] * DEAD_KEPT, False),
            # the 17th declined key cannot be told, so it cannot pass
            ("one more declined than is kept, by the count as expected",
             [Step("e" * 16 + "q0\x1b\x1b1+1=", dead="eq")], [(24, 17)], [E] * DEAD_KEPT, True),
            ("more declined than are kept, all of them dead keys",
             [Step("e" * 20, dead="e")], [(20, 20)], [E] * DEAD_KEPT, True),
            ("fewer keys kept than the count says there are", [basic_e], [(8, 1)], [], True)):
        if (dead_key_fault(steps, counts, declined) is not None) != fault:
            bad.append(f"declined keys: {what}: {'passed' if fault else 'failed'}")
    if declined_keys(b"e" + bytes([ord("e") | 0x80]) + b"q" + bytes(13), 2) != \
            [("e", False), ("e", True)]:
        bad.append("declined_keys misreads CVDeadKeys")
    # beeps: counted from the case's start, the first step's too, and round the counter
    case = Stepped([S("1", "", 9, 0, 1), S("2", "", 9, 0, 1)], None, [])
    if case.beeps() != [1, 0] or beeps_between([65535, 0, 0, 2]) != [1, 0, 2]:
        bad.append(f"beeps read as {case.beeps()} and {beeps_between([65535, 0, 0, 2])}")
    # the tape: the case's own lines, by their count: none, some, and a whole turn of it
    lines = [f"line {k}" for k in range(24)]
    for n, want in ((0, []), (2, lines[-2:]), (24, lines), (30, lines)):
        if tape_tail(lines, n) != want:
            bad.append(f"the last {n} tape lines: {tape_tail(lines, n)}")
    # whose results: by the case's place and its keys
    a, b = [Step("2*3=")], [Step("2x3=")]
    got = Stepped([], None, [], index=0, case=a)
    if not got.is_of(0, a) or got.is_of(1, a) or got.is_of(0, b) or \
            Stepped([], None, []).is_of(0, a):
        bad.append("Stepped.is_of takes one case's results for another's")
    bad += selftest_results()
    # the size of a case's vector does not depend on the machine: no snapshot
    # before its first key
    c = fake_calc()
    c._labels = {}
    if c.encode_steps([Step("1+1=", prefix="\x1b\x1b")]) != QUIET + b"\x1b\x1b1+1=" + SNAPSHOT:
        bad.append("encode_steps: a case's vector has more in it than its steps")
    return bad


def selftest_results():
    """stepped_from: every case of the table has a result or says it
    has none; a batch that never ended is not a clean run.  ->
    failures (strings)."""
    import types
    bad = []
    one = [Step("1+1=", prefix="\x1b\x1b")]
    names = [n for n, _ in PROBES]
    snap = (b"2\0" + b"1+1 =\0" + struct.pack("<3H", 0, 0, 0) + bytes(10)
            + struct.pack("<3H", 0, 0, 6))

    def result(index):
        words = {"CVKeys": 6}
        probes = [struct.pack("<H", words.get(n, 0)) if size == 2 else bytes(size)
                  for n, size in PROBES]
        out = types.SimpleNamespace(data=snap, probes=probes, truncated=False,
                                    wanted=len(snap), failures=[], crashed=False)
        return types.SimpleNamespace(index=index, outcome="pass", why=[], output=out,
                                     shard=0, hang=None)

    def batch_of(results, hangs=()):
        return types.SimpleNamespace(results=results, hangs=list(hangs))
    try:
        ok = stepped_from([one], batch_of([result(0)]), names)
        if len(ok) != 1 or ok[0].why or ok[0].steps[0].display != "2":
            bad.append(f"one case and its result: {ok[0].why if ok else 'nothing'}")
    except Exception as e:  # noqa: BLE001
        bad.append(f"one case and its result: {type(e).__name__}: {e}")
        return bad
    # BatchResult([]) for one submitted case came back as [], and the fuzz run
    # said "0 failures"
    none = stepped_from([one], batch_of([]), names)
    if len(none) != 1 or not none[0].why or not none[0].is_of(0, one):
        bad.append(f"no result for the one case: {[s.why for s in none]}")
    short = stepped_from([one, one, one], batch_of([result(0), result(2)]), names)
    if [bool(s.why) for s in short] != [False, True, False]:
        bad.append(f"three cases and results for two: {[s.why for s in short]}")
    twice = stepped_from([one, one], batch_of([result(0), result(0)]), names)
    if [bool(s.why) for s in twice] != [True, True]:
        bad.append(f"two cases and two results for the first: {[s.why for s in twice]}")
    turned = stepped_from([one, one], batch_of([result(1), result(0)]), names)
    if [s.index for s in turned] != [0, 1] or any(s.why for s in turned):
        bad.append("results out of order were not put in the table's")
    try:
        stepped_from([one], batch_of([result(0), result(5)]), names)
        bad.append("a result for a case the table has not was taken")
    except AssertionError:
        pass
    hang = types.SimpleNamespace(after=[0, 1], what="the runner did not finish the batch")
    hung = stepped_from([one, one, one], batch_of([result(0), result(1), result(2)], [hang]),
                        names)
    if [bool(s.why) for s in hung] != [False, True, False]:
        bad.append(f"a batch that never ended: {[s.why for s in hung]}")
    return bad


if __name__ == "__main__":
    import sys
    problems = selftest()
    for line in problems:
        print("SELF-TEST FAILED:", line)
    print(f"calctest self-test: {len(problems)} failure(s)")
    sys.exit(1 if problems else 0)
