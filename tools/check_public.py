#!/usr/bin/env python3
"""check_public.py -- is this tree fit to publish?

    python3 tools/check_public.py [ROOT] [--names FILE]

Looks through every text file under ROOT (default: this checkout) for
what belongs to the project's private side and not in a published tree:
the name of a private review tool, a private ticket's id, a note of a
review's round or number, a private pull request's number, a commit of a
dependency's private history, the name of the private forge, and a path
in somebody's home directory.  With --names it also looks for the names
in FILE, which is not in this repository and is never published: one
`domain NAME`, `machine NAME` or `user NAME` to a line (# starts a
comment); domains and machines are found anywhere, in any case, users as
whole words.

Each find is one line, `path:line: rule`: the file, the line and the
rule's name, never the text that matched (what this prints may itself be
published, in a CI log).  Exit status 1 if anything was found, 2 if the
tree or the names could not be read, 0 if the tree is clean.  Without
--names it says that the private names were not looked for.

The CI directory is not looked in: a published tree leaves it out.  In a
git checkout the files are the tracked ones; elsewhere, every file but
build products.

The words the rules look for are put together from pieces below, so
that this file, and its test, pass the check they make.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

# the directory a published tree leaves out, and so the one not looked in
CI_DIR = "." + "for" + "gejo"
SKIP_DIRS = (".git", CI_DIR, "build", "__pycache__", ".venv")

# commits of the dependency's private history that this project's comments once named
_COMMITS = ("59" "51016", "f5" "c67b8", "2c" "3b654", "e7" "820c8", "d8" "8e6c5", "a2" "269b8",
            "c0" "5f6a9", "b4" "10b4b", "42" "11cf1")

# (the rule's name, what it finds): case ignored
RULES = (
    ("review-tool", r"\b" + "co" + r"dex\b"),
    ("ticket-id", r"\b" + "GS" + r"TEST-\d+"),
    ("review-round", r"\b" + "rou" + r"nd \d"),
    ("review-number", r"\b" + "rev" + r"iew #\d"),
    ("private-pull-request", r"\b(?:" + "P" + r"R|pull request) #\d"),
    ("private-commit", r"\b(?:" + "|".join(_COMMITS) + r")"),
    ("private-forge", "for" + "gejo"),
    ("home-path", "/" + "Users/|/" + r"home/\w"),
)

KINDS = ("domain", "machine", "user")


class Problem(Exception):
    """The tree or the names file could not be read."""


def read_names(path) -> list:
    """The names file -> [(rule, pattern)].  Problem if a line is not
    `domain|machine|user NAME`."""
    try:
        text = Path(path).read_text()
    except OSError as e:
        raise Problem(f"cannot read the names file: {e.strerror}") from None
    rules = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 2 or parts[0] not in KINDS:
            raise Problem(f"names file, line {n}: expected `domain|machine|user NAME`")
        kind, name = parts
        pattern = re.escape(name)
        if kind == "user":
            pattern = r"(?<![A-Za-z0-9])" + pattern + r"(?![A-Za-z0-9])"
        rules.append((f"private-{kind}", pattern))
    return rules


def files(root: Path) -> list:
    """The files to look in, as paths relative to `root`, sorted."""
    if (root / ".git").exists():
        try:
            out = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True,
                                 check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            raise Problem(f"cannot list the files git tracks in {root}") from None
        found = [Path(p) for p in out.decode("utf-8", "surrogateescape").split("\0") if p]
    else:
        found = [p.relative_to(root) for p in root.rglob("*") if p.is_file() or p.is_symlink()]
    return sorted(p for p in found if not any(part in SKIP_DIRS for part in p.parts))


def check(root, names=()) -> list:
    """-> [(path, line number, rule)] for everything found under `root`.
    `names`: read_names()'s rules.  A file's own name is looked at too
    (line 0)."""
    root = Path(root)
    if not root.is_dir():
        raise Problem(f"{root} is not a directory")
    rules = [(name, re.compile(pattern, re.I)) for name, pattern in (*RULES, *names)]
    found = []
    for rel in files(root):
        for name, rx in rules:
            if rx.search(str(rel)):
                found.append((str(rel), 0, name))
        path = root / rel
        if path.is_symlink():
            lines = [str(path.readlink())]
        else:
            try:
                data = path.read_bytes()
            except OSError as e:
                raise Problem(f"cannot read {rel}: {e.strerror}") from None
            # (a binary file is looked through as well: a name is a name there too)
            lines = data.decode("utf-8", "replace").splitlines()
        for n, line in enumerate(lines, 1):
            for name, rx in rules:
                if rx.search(line):
                    found.append((str(rel), n, name))
    return found


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Fail if a tree holds what is private to the project.")
    ap.add_argument("root", nargs="?", default=str(Path(__file__).resolve().parent.parent),
                    help="the tree to look through (default: this checkout)")
    ap.add_argument("--names", metavar="FILE",
                    help="private names to look for: `domain|machine|user NAME` lines")
    args = ap.parse_args(argv)
    try:
        names = read_names(args.names) if args.names else []
        found = check(args.root, names)
    except Problem as e:
        print(f"check_public: {e}", file=sys.stderr)
        return 2
    for path, line, rule in found:
        print(f"{path}:{line}: {rule}")
    if not args.names:
        print("check_public: no --names file: the private names were not looked for",
              file=sys.stderr)
    if found:
        print(f"check_public: {len(found)} private thing(s) in {args.root}", file=sys.stderr)
        return 1
    print(f"check_public: nothing private in {args.root}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
