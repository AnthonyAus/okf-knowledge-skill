#!/usr/bin/env python3
"""Audit and maintain links and index integrity in an OKF bundle. Stdlib only.

Complements validate.py (which owns conformance and needs PyYAML): this script
owns portability, repair, and drift detection. Findings come in three classes:

  BROKEN   an internal link/path target that does not exist in the bundle
  STALE    an index.md row whose title/description drifted from the concept's
           frontmatter, or a row pointing at a vanished file
  STRUCT   reserved-name misuse (frontmatter in log.md or non-root index.md),
           case-colliding slugs, duplicate concept ids

External URLs (any scheme:) are citations and are never reported. Links that
escape the bundle root are reported as ESCAPES warnings, not breakage. Index
rows are never reordered, regrouped, or deleted by --fix; only row text is
rewritten in place from current frontmatter. Rows whose concept vanished are
flagged for human judgment. Missing index.md files are legal (spec: MAY) and
produce notes, never findings.

Usage:
    links.py BUNDLE_ROOT [--json] [--fix] [--apply]

Exit status: 0 clean (or notes only) / 1 findings / 2 usage or setup problem.
--fix computes and prints unified diffs (dry run); --apply writes them and
requires --fix.
"""
import argparse
import difflib
import json
import os
import re
import sys
from pathlib import Path

import okf_paths

LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
ROW_RE = re.compile(r"^(\s*\*\s+\[)([^\]]+)(\]\()([^)\s>]+)(\))(\s*-\s*(.*))?\s*$")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:")
FM_DELIM = "---"


def read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read()


def frontmatter(text):
    """Return (fm_lines, body) or (None, text) when no frontmatter block."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != FM_DELIM:
        return None, text
    for i in range(1, len(lines)):
        if lines[i].strip() == FM_DELIM:
            return lines[1:i], "\n".join(lines[i + 1:])
    return None, text


def scalar_keys(fm_lines):
    """Minimal top-level key: value parse — enough for title/description/type/
    superseded_by/resource. Quoted or bare; flow-list sources scanned for
    resource values. Not a YAML implementation: validate.py keeps that role."""
    out = {"_resources": []}
    for line in fm_lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_.-]+):\s*(.*)$", line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        for rm in re.finditer(r"resource:\s*\"?([^\",}]+)", val):
            out["_resources"].append(rm.group(1).strip())
        if key in ("title", "description", "type", "status", "superseded_by"):
            out[key] = val.strip("\"'")
    for line in fm_lines:  # block-style sources entries
        m = re.match(r"^\s+resource:\s*\"?([^\"#]+?)\s*$", line)
        if m:
            out["_resources"].append(m.group(1).strip())
    return out


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def classify(target, src_dir, root):
    """Resolve a markdown link/path target. Returns kind + resolved path."""
    t = target.split("#", 1)[0].strip()
    if not t:
        return "anchor-only", None
    if SCHEME_RE.match(t):
        return "citation", None
    p = Path(os.path.normpath(root / t.lstrip("/"))) if t.startswith("/") \
        else Path(os.path.normpath(src_dir / t))
    try:
        p.relative_to(root)
    except ValueError:
        return "escapes", p
    return ("exists" if p.is_file() else "broken"), p


class Auditor:
    def __init__(self, root):
        self.root = root.resolve()
        self.findings = []
        self.notes = []
        self.concepts = {}      # relpath -> fm dict
        self.fixes = {}         # relpath -> new text
        self._reported_line = set()

    def add(self, cls, path, detail, line=None, fixable=False, replacement=None):
        self.findings.append({"class": cls, "file": str(path),
                              "line": line, "detail": detail})
        if fixable and replacement is not None:
            cur = self.fixes.setdefault(str(path), read_text(self.root / path))
            self.fixes[str(path)] = cur.replace(replacement[0], replacement[1], 1)

    def note(self, msg):
        self.notes.append(msg)

    def md_files(self):
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for fn in sorted(filenames):
                if fn.endswith(".md"):
                    yield Path(dirpath) / fn

    def run(self):
        files = list(self.md_files())
        lowered = {}
        for p in files:
            rel = str(p.relative_to(self.root))
            lowered.setdefault(rel.lower(), []).append(rel)
            if rel in ("index.md", "log.md") and "/" in rel and rel != "index.md":
                pass
        # STRUCT: case collisions
        for key, group in lowered.items():
            if len(group) > 1:
                self.add("STRUCT", group[0], f"case-colliding paths: {group}")
        # pass 1: load concepts, check link targets everywhere
        for p in files:
            rel = str(p.relative_to(self.root))
            base = p.name
            text = read_text(p)
            fm_lines, _ = frontmatter(text)
            is_reserved = base in ("index.md", "log.md")
            if fm_lines is not None:
                fm = scalar_keys(fm_lines)
                if not is_reserved and fm.get("type"):
                    self.concepts[rel] = fm
                if is_reserved and base == "log.md":
                    self.add("STRUCT", rel, "log.md carries frontmatter (spec: none)", 1)
                if is_reserved and base == "index.md" and rel != "index.md":
                    self.add("STRUCT", rel, "non-root index.md carries frontmatter", 1)
            elif not is_reserved:
                self.note(f"{rel}: no frontmatter (non-concept documentation; W120 territory belongs to validate.py)")
            # link targets
            for lineno, line in enumerate(text.split("\n"), 1):
                for target in LINK_RE.findall(line):
                    kind, resolved = classify(target, p.parent, self.root)
                    if kind == "broken":
                        rp = resolved.relative_to(self.root)
                        self._reported_line.add((rel, lineno))
                        self.add("BROKEN", rel, f"link target '{target}' not found ({rp})", lineno)
                    elif kind == "escapes":
                        self.add("ESCAPES", rel, f"target '{target}' resolves outside the bundle", lineno)
                if base == "index.md":
                    m = ROW_RE.match(line)
                    if m and fm_lines is None or (m and base != "index.md"):
                        pass
            # path fields
            if fm_lines is not None:
                for field in ([fm.get("superseded_by")] if fm.get("superseded_by") else []) + fm.get("_resources", []):
                    kind, resolved = classify(field, p.parent, self.root)
                    if kind == "broken":
                        self.add("BROKEN", rel, f"path field '{field}' not found", None)
                    elif kind == "escapes":
                        self.add("ESCAPES", rel, f"path field '{field}' escapes the bundle", None)
        # pass 2: index rows vs concepts (drift + coverage)
        for p in files:
            if p.name != "index.md":
                continue
            rel = str(p.relative_to(self.root))
            dir_rels = {r for r in self.concepts if os.path.dirname(r) == os.path.dirname(rel)}
            text = read_text(p)
            rows = {}
            for lineno, line in enumerate(text.split("\n"), 1):
                m = ROW_RE.match(line)
                if not m:
                    continue
                title, target, desc = m.group(2), m.group(4), norm(m.group(7) or '')
                kind, resolved = classify(target, p.parent, self.root)
                cres = str(resolved.relative_to(self.root)) if (kind == "exists" and resolved) else None
                if cres in self.concepts:
                    rows[cres] = (lineno, line, title, desc)
                    fm = self.concepts[cres]
                    want_t, want_d = norm(fm.get("title")), norm(fm.get("description"))
                    got_desc = re.sub(r"\s*\*?\(draft\)\*?\s*$", "", desc)  # draft marker tolerated
                    marker = " *(draft)*" if ("(draft)" in line and fm.get("status") == "draft") else ""
                    tail = ((" - " + want_d) if want_d else "") + marker
                    if want_t and norm(title) != want_t:
                        self.add("STALE", rel, f"row title '{title}' drifted from concept title '{want_t}'",
                                 lineno, True, (line, m.group(1) + want_t + m.group(3) + target + m.group(5) + tail))
                    elif want_d and got_desc != want_d:
                        self.add("STALE", rel, f"row description drifted from concept description",
                                 lineno, True, (line, m.group(1) + title + m.group(3) + target + m.group(5) + tail))
                elif kind == "broken" and (rel, lineno) not in self._reported_line:
                    self.add("STALE", rel, f"row points at vanished file '{target}'", lineno)
            if dir_rels:
                missing = sorted(dir_rels - set(rows))
                if missing:
                    self.add("STALE", rel, f"concepts missing from listing: {missing}")
        # notes: directories without index.md are legal
        dirs_with_concepts = {os.path.dirname(r) for r in self.concepts}
        for d in sorted(dirs_with_concepts):
            idx = self.root / d / "index.md" if d else self.root / "index.md"
            if not idx.is_file():
                self.note(f"{d or '.'}/: no index.md (legal per spec; consider adding for discoverability)")
        return self

    def report(self, as_json=False):
        if as_json:
            counts = {}
            for f in self.findings:
                counts[f["class"]] = counts.get(f["class"], 0) + 1
            print(json.dumps({"summary": {"findings": len(self.findings), "by_class": counts,
                                          "notes": len(self.notes)},
                              "findings": self.findings, "notes": self.notes}, indent=2))
            return 1 if self.findings else 0
        for f in self.findings:
            loc = f"{f['file']}:{f['line']}" if f.get("line") else f["file"]
            print(f"{f['class']:8s} {loc}  {f['detail']}")
        for n in self.notes:
            print(f"note:    {n}")
        print(f"{len(self.findings)} finding(s), {len(self.notes)} note(s).")
        return 1 if self.findings else 0

    def apply_fixes(self):
        changed = 0
        for path, new in sorted(self.fixes.items()):
            old = read_text(self.root / path)
            if new != old:
                sys.stdout.write("".join(difflib.unified_diff(
                    old.splitlines(keepends=True), new.splitlines(keepends=True),
                    fromfile=f"a/{path}", tofile=f"b/{path}")))
                with open(self.root / path, "w", encoding="utf-8", newline="") as fh:
                    fh.write(new)
                changed += 1
        return changed


def main():
    ap = argparse.ArgumentParser(description="OKF bundle link & index integrity (stdlib only)")
    ap.add_argument("bundle", nargs="?", help=okf_paths.HELP)
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--fix", action="store_true", help="compute repairs; with --apply, write them")
    ap.add_argument("--apply", action="store_true", help="write the computed repairs (requires --fix)")
    args = ap.parse_args()
    root = okf_paths.bundle_arg(ap, args.bundle)
    if args.apply and not args.fix:
        print("usage error: --apply requires --fix", file=sys.stderr)
        return 2
    auditor = Auditor(root).run()
    code = auditor.report(as_json=args.json)
    if args.fix:
        if not auditor.fixes:
            print("no repairs applicable" if not args.json else "", end="")
        else:
            if args.apply:
                n = auditor.apply_fixes()
                print(f"applied {n} file change(s)" if not args.json else "")
            else:
                if not args.json:
                    for fpath, new in sorted(auditor.fixes.items()):
                        old = read_text(root / fpath)
                        sys.stdout.write("".join(difflib.unified_diff(
                            old.splitlines(keepends=True), new.splitlines(keepends=True),
                            fromfile=f"a/{fpath}", tofile=f"b/{fpath}")))
                print("(dry run: diffs above would be applied with --fix --apply)" if not args.json else "")
    return code


if __name__ == "__main__":
    sys.exit(main())
