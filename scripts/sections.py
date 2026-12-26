#!/usr/bin/env python3
"""Section map and section slice for a concept in the OKF bundle. OPTIONAL.

Needs a build of the semantic layer, which is not part of this skill. Every other
verb in the skill works without it; with no binaries present this script says so and
exits, and the plain ladder in references/explore.md stands alone.

Why it exists: a large concept has to be read whole to find one rule in it. A 70KB
concept read four times in one session is the measured case that motivated it.
`list` gives the map, `slice` returns one section's text and nothing else.

This is a wrapper, not a second implementation. The reading — headings, spans,
the text under each — lives in sem-patterns/sem-ask, pinned by the ontology
contract bundle-structure.yaml. A Python copy of that logic here would be a
second meaning for the same heading, and the two would drift the first time
either changed.

    sections.py list  --target process/onboarding
    sections.py slice --target process/onboarding --name "First week"

Spans are body-relative: the reader sees a concept without its frontmatter, so
a span is not a line number in the file. That is stated in the contract rather
than corrected, because a span that looks absolute and is not is worse than one
labelled.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import okf_paths

BIN_DIR = None  # --bin-dir; also read from $OKF_SEM_BIN


def find_bin(name: str, bundle: Path) -> str:
    """A semantic-layer binary: --bin-dir, $OKF_SEM_BIN, PATH, or a local build.

    The last is a convenience, not a dependency: a repo that builds the semantic
    layer in the conventional `tools/semantic-layer` workspace gets it for free, and
    one that does not build it gets the message below."""
    for d in filter(None, (BIN_DIR, os.environ.get("OKF_SEM_BIN"))):
        candidate = Path(d).expanduser() / name
        if candidate.is_file():
            return str(candidate)
    found = shutil.which(name)
    if found:
        return found
    root = bundle.parent.parent
    for profile in ("debug", "release"):
        built = root / "tools" / "semantic-layer" / "target" / profile / name
        if built.is_file():
            return str(built)
    sys.exit("%s not found. Section reading lives in the semantic layer, which is not "
             "part of this skill: put a build of it on PATH or pass --bin-dir DIR. "
             "Without one, the plain ladder in references/explore.md stands alone." % name)


def facts_dir(bundle: Path) -> Path:
    """Extraction output for this call. Sections are a property of the document,
    so a stale cache would answer about a bundle that no longer exists."""
    out = Path(tempfile.mkdtemp(prefix="okf-sections-"))
    r = subprocess.run(
        [find_bin("sem-patterns", bundle), str(bundle), str(out)],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        shutil.rmtree(out, ignore_errors=True)
        sys.exit("sem-patterns failed: %s" % r.stderr.strip())
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["list", "slice"])
    ap.add_argument("--target", required=True, help="concept id, e.g. process/onboarding")
    ap.add_argument("--name", help="heading text, required for slice")
    ap.add_argument("--bundle", help=okf_paths.HELP)
    ap.add_argument("--bin-dir", help="directory holding sem-patterns and sem-ask")
    ap.add_argument("--facts", help="reuse an existing facts directory instead of extracting")
    args = ap.parse_args()

    if args.command == "slice" and not args.name:
        # An absent name would return every section of the concept, which is the
        # document whole — the one thing a slice exists to avoid.
        ap.error("slice needs --name (an absent name returns the whole document)")

    global BIN_DIR
    BIN_DIR = args.bin_dir
    bundle = okf_paths.bundle_arg(ap, args.bundle)
    facts = Path(args.facts) if args.facts else facts_dir(bundle)
    tmpl = "sections-of" if args.command == "list" else "section"
    cmd = [find_bin("sem-ask", bundle), str(facts), "--q", tmpl, "--arg", "target=%s" % args.target]
    if args.name:
        cmd += ["--arg", "name=%s" % args.name]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if not args.facts:
        shutil.rmtree(facts, ignore_errors=True)
    if r.stderr.strip():
        print(r.stderr.strip(), file=sys.stderr)
    sys.stdout.write(r.stdout)
    return r.returncode


if __name__ == "__main__":
    raise SystemExit(main())
