#!/usr/bin/env python3
"""Structural refine pass for an imported concept.

Removes the page furniture a flat PDF conversion leaves behind, promotes the
printed section titles to real headings, restores bullets the extractor dropped,
marks worked examples, and reflows wrapped prose — without touching wording.

The pass is destructive, so it previews by default and only writes with --write.
It refuses to write a file it cannot verify.

    python3 refine.py path/to/concept.md --chapter CONTENTION      # preview
    python3 refine.py path/to/concept.md --chapter CONTENTION --write
    python3 refine.py --check path/to/concept.md                   # lint only

--chapter names the running head (the book's chapter title in caps). Lines equal
to it are furniture; every other all-caps line is a section title.
"""
from __future__ import annotations

import argparse
import collections
import re
import sys

FOLIO = re.compile(r'^\d+\s*[A-Z][A-Z 0-9\-]+$')
ALLCAPS = re.compile(r'^[A-Z][A-Z 0-9\-&]{2,40}$')
DINGBAT = '\x80'

# Words that stay lower-case in a title, and acronyms that stay upper-case.
TITLE_LOWER = {'the', 'a', 'an', 'and', 'of', 'to', 'in', 'on', 'at', 'by',
               'or', 'is', 'it', 'for', 'with', 'as', 'from', 'into'}
TITLE_ACRONYM = {'GM', 'UI', 'LA', 'TV', 'AI', 'D6', 'OKF'}


def titlecase(text: str) -> str:
    out = []
    for w in text.split():
        if w in TITLE_ACRONYM:
            out.append(w)
        elif w.lower() in TITLE_LOWER:
            out.append(w.lower())
        else:
            out.append(w[0].upper() + w[1:].lower())
    return ' '.join(out)


def load_wordlist():
    try:
        with open('/usr/share/dict/words') as fh:
            return {w.strip().lower() for w in fh}
    except OSError:
        return set()


def repair_initial(line: str, words: set, known: set) -> str:
    """Rejoin a first word the typesetter split: 'M artini' -> 'Martini'.

    Only ever applied to the first line of a paragraph, and only when the joined
    form is a real word. Mid-paragraph the same rule would turn 'I now add' into
    'Inow add', so it is not applied there.
    """
    parts = line.split(' ', 1)
    if len(parts) < 2:
        return line
    head, rest = parts
    if not re.fullmatch(r"[A-Z][a-z]{0,3}", head):
        return line
    frag = rest.split(' ')[0]
    joined = head + frag
    if len(head) >= 3 and head.lower() in words and joined.lower() not in words:
        return line                      # "See page", "As best" — not an artifact
    if joined in words or (joined in known and len(head) <= 3):
        return joined + (' ' + rest if rest else '')
    return line


def split_frontmatter(text: str):
    if not text.startswith('---\n'):
        return '', text
    parts = text.split('---\n', 2)
    return parts[1], parts[2]


def structural_pass(lines, stats, words, known):
    out, i, in_example = [], 0, False
    while i < len(lines):
        raw = lines[i]
        s = raw.strip()

        if FOLIO.match(s) or (s and s == stats.get('_chapter')):
            stats['furniture'] += 1
            i += 1
            continue

        if s == 'IN THIS CHAPTER:':
            i += 1
            while i < len(lines) and (lines[i].strip().startswith(DINGBAT)
                                     or lines[i].strip().startswith('')):
                i += 1
                stats['furniture'] += 1
            continue

        if ALLCAPS.match(s) and 1 <= len(s.split()) <= 6:
            multi = len(s.split()) >= 2
            nxt = next((x.strip() for x in lines[i + 1:i + 4] if x.strip()), '')
            if multi:
                in_example = False
            elif in_example:
                i += 1                     # a bare label inside an example is a figure label
                stats['figure_labels'] += 1
                continue
            elif len(nxt) <= 60:
                i += 1                     # a one-word title must open prose, not a value list
                continue
            out.append('## ' + titlecase(s))
            out.append('')
            stats['headings'] += 1
            i += 1
            continue

        if s in ('ExAMPLE', 'EXAMPLE'):
            out.append('### Worked example')
            out.append('')
            stats['examples'] += 1
            in_example = True
            i += 1
            continue

        if DINGBAT in raw:
            body = raw.lstrip(DINGBAT + ' ').lstrip()
            # only a colon marks a definition; everything else is a prose bullet
            # whose first word must NOT be bolded as a term
            m = re.match(r'^([A-Z][a-z]+):\s+(.*)$', body)
            item = '- **' + m.group(1) + '** — ' + m.group(2) if m else '- ' + body
            # a bullet's wrapped tail sits at the margin, not indented; absorb it
            j = i + 1
            while j < len(lines) and lines[j].strip() and DINGBAT not in lines[j] \
                    and not lines[j].startswith((' ', '#', '|')):
                item += ' ' + lines[j].strip()
                j += 1
            out.append(item)
            stats['bullets'] += 1
            i = j
            continue

        out.append(raw.rstrip())
        i += 1
    return out


def reflow(lines, words, known):
    """Join wrapped prose into paragraphs. Inside a worked example, line breaks
    carry meaning (dialogue), so those lines are left exactly as they are."""
    out, para, starts = [], [], []
    in_example = False

    def flush():
        nonlocal para, starts
        if para:
            if starts and starts[0]:
                para[0] = repair_initial(para[0], words, known)
            t = re.sub(r'\s+', ' ', ' '.join(para)).strip()
            t = re.sub(r'(\w)- (\w)', r'\1\2', t)      # rejoin hyphenated line breaks
            out.append(t)
            out.append('')
            para, starts = [], []

    for line in lines:
        if line.startswith('### Worked example'):
            in_example = True
        elif line.startswith('## '):
            in_example = False
        if in_example and line.strip():
            flush()
            out.append(line.strip())
            out.append('')
            continue
        if not line.strip():
            flush()
            continue
        if line.startswith(('#', '|', '- ')):
            flush()
            if out and out[-1].strip() and not out[-1].startswith('|'):
                out.append('')
            out.append(line)
            if not line.startswith('|'):
                out.append('')
            continue
        indented = line.startswith(' ')
        if indented:
            flush()
        para.append(line.strip())
        starts.append(indented)
    flush()
    return out


def table_spacing(lines):
    """A table is a block: rows adjacent, delimiter under its header, blank line
    before the first row. A paragraph pass that tidies spacing will happily
    separate every row and break the table."""
    out = []
    for line in lines:
        if line.startswith('|') and out and out[-1].strip() and not out[-1].startswith('|'):
            out.append('')
        out.append(line)
    return out


def verify(text: str) -> list:
    problems = []
    if DINGBAT in text:
        problems.append(f'{text.count(DINGBAT)} unmapped bullet glyph(s)')
    # a bullet is a prompt; one that runs to a page has swallowed a section
    for l in text.split('\n'):
        if l.startswith('- ') and len(l) > 1200:
            problems.append(f'bullet of {len(l)} chars has swallowed surrounding prose')
    lines = text.split('\n')
    for i, line in enumerate(lines):
        if re.search(r'\b\w+- \w+', line):
            problems.append(f'line {i + 1} keeps a line-break hyphen and a space: '
                            f'{re.search(chr(92)+"b"+chr(92)+"w+- "+chr(92)+"w+", line).group(0)}')
        if line.startswith(('|', '#')):
            continue
        if re.search(r'(?<=\S)  +(?=\S)', line):
            problems.append(f'line {i + 1} has a doubled space')
        if re.search(r',[a-z]', line):
            problems.append(f'line {i + 1} is missing a space after a comma')
    for i, line in enumerate(lines):
        if FOLIO.match(line.strip()) and line.strip():
            problems.append(f'folio line {i + 1}: {line.strip()[:30]}')
        if line.strip() == 'IN THIS CHAPTER:':
            problems.append(f'printed contents block at line {i + 1}')
        if line.startswith('|'):
            prev = lines[i - 1] if i > 0 else ''
            if prev.strip() and not prev.startswith('|'):
                problems.append(f'table row {i + 1} is not adjacent to the table above it')
            if (line.startswith('| ---') or line.startswith('|---')) and \
               not (i > 0 and lines[i - 1].startswith('|')):
                problems.append(f'delimiter row {i + 1} has no header above it')
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines) and j > i + 1 and lines[j].startswith('|'):
                problems.append(f'table row {i + 1} is separated from the next row by blank line(s)')
    return problems


def refine(text: str, chapter: str = ''):
    words = load_wordlist()
    fm, body = split_frontmatter(text)
    known = set(re.findall(r'\b[A-Za-z]{3,}\b', body))
    stats = collections.Counter()
    stats['_chapter'] = chapter
    lines = structural_pass(body.split('\n'), stats, words, known)
    lines = table_spacing(reflow(lines, words, known))
    text = re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip('\n')
    stats.pop('_chapter', None)
    return '---\n' + fm + '---\n\n' + text, stats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('path')
    ap.add_argument('--chapter', default='', help='the running head to strip (chapter title, caps)')
    ap.add_argument('--write', action='store_true', help='replace the file (default: preview only)')
    ap.add_argument('--check', action='store_true', help='lint the file, do not refine it')
    args = ap.parse_args(argv)

    with open(args.path) as fh:
        original = fh.read()

    if args.check:
        problems = verify(original)
        for p in problems:
            print(f'{args.path}: {p}')
        print(f'{args.path}: {"NOT conformant" if problems else "conformant"}')
        return 1 if problems else 0

    new, stats = refine(original, args.chapter)
    problems = verify(new)

    print(f'{args.path}')
    for k in ('furniture', 'headings', 'bullets', 'examples', 'figure_labels'):
        if stats.get(k):
            print(f'  {k:<14} {stats[k]}')
    print(f'  {"lines":<14} {original.count(chr(10))} -> {new.count(chr(10))}')
    if problems:
        print('  would NOT install:')
        for p in problems[:10]:
            print(f'    {p}')
        return 1
    if args.write:
        with open(args.path, 'w') as fh:
            fh.write(new)
        print('  written')
    else:
        print('  preview only — pass --write to install')
    return 0


if __name__ == '__main__':
    sys.exit(main())
