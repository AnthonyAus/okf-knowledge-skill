#!/usr/bin/env python3
"""Locate the bundle: one rule, shared by every script in this skill.

A bundle is a directory of markdown concepts, conventionally `assets/knowledge` at
the root of the repo an agent works in. Every script here takes it as an argument;
when no argument is given, the same rule resolves it, so a caller never has to know
the layout:

  1. the explicit argument (positional `bundle`, or `--bundle` where there is one)
  2. $OKF_BUNDLE
  3. `assets/knowledge` under the working directory
  4. the nearest ancestor of the working directory — or of this script — that holds
     `assets/knowledge/index.md`

A bundle that is not found is a usage error, never an empty result. An empty result
would read as an empty bundle, and an empty bundle is a different claim.
"""
from __future__ import annotations

import os
from pathlib import Path

RELATIVE = ("assets", "knowledge")
MARKER = "index.md"

HELP = ("bundle root (default: assets/knowledge, resolved from the argument, "
        "$OKF_BUNDLE, the working directory, or its ancestors)")


def is_bundle(path: Path) -> bool:
    """True when `path` is a bundle root — the directory holding the concepts."""
    return (path / MARKER).is_file()


def find_bundle() -> Path | None:
    """The bundle, or None. Never raises: the caller decides how to fail.

    A set $OKF_BUNDLE that does not resolve is a failure, not a fallthrough: the
    caller named a bundle, and quietly reading a different one is worse than saying
    so."""
    env = os.environ.get("OKF_BUNDLE")
    if env:
        candidate = Path(env).expanduser()
        return candidate if is_bundle(candidate) else None
    for start in (Path.cwd(), Path(__file__).resolve().parent):
        for parent in (start, *start.parents):
            candidate = parent.joinpath(*RELATIVE)
            if is_bundle(candidate):
                return candidate.resolve()
    return None


def explain() -> str:
    return ("no OKF bundle found: looked for assets/knowledge/index.md under the "
            "working directory and its ancestors. Pass the bundle root as an "
            "argument, or set $OKF_BUNDLE to a bundle root.")


def bundle_arg(parser, explicit, help: str = HELP) -> Path:
    """Resolve the bundle argument, or die with a usage error (exit 2)."""
    if explicit:
        path = Path(str(explicit)).expanduser()
        if not path.is_dir():
            parser.error(f"'{explicit}' is not a directory")
        return path.resolve()
    found = find_bundle()
    if found is None:
        parser.error(explain())
    return found
