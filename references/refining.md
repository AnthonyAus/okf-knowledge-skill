# Refining imports: what the converter left behind

`import.py` produces verbatim text in one cited concept. This is the pass that turns it into
knowledge, by input type. Read it when an import is complete and the owner has asked for the
material to be usable — not before.

Why the pass looks like this is in
[../lessons/](../lessons/index.md): what the converter cannot infer, and what a lossy conversion
does to a grid.

## The mechanical part is scripted

`scripts/refine.py` does steps 2, 4 (the furniture, headings, bullets and example markers) and the
spacing pass in one go, with the render check as a gate — it previews by default and refuses to
install a file it cannot verify.

```bash
python3 scripts/refine.py path/to/concept.md --chapter CONTENTION   # preview, print what it would do
python3 scripts/refine.py path/to/concept.md --chapter CONTENTION --write
python3 scripts/refine.py --check path/to/concept.md                # lint: furniture, folios, broken tables
```

`--chapter` names the running head (the book's chapter title in caps): lines equal to it are
furniture, every other all-caps line is a section title. Run `--check` over a folder as a lint —
it is idempotent, so a file that is already clean reports nothing.

`--check` covers furniture, folios, split table rows, unmapped bullet glyphs, bullets that have
swallowed a section, and the spacing defects a flat conversion leaves: a line-break hyphen kept
along with its space, doubled spaces, a missing space after a comma.

It does **not** do the work that needs judgement: rebuilding a table from the source's geometry,
rewriting a description, deciding whether a bare label is a heading or a figure label. Those stay
with the agent. Use the script for the pass, then read what it produced.

## The pass, in order

1. **Reconcile against the source's own table of contents.** Every section the document promises
   is a completeness check: a missing chapter, an image-only table, a dropped appendix shows up
   here and nowhere else. Then confirm the *fields* are populated — a section that exists is not a
   section that is filled, and a blank in the source is a fact to record, not a value to invent.
   [../lessons/gaps-are-facts-not-holes.md](../lessons/gaps-are-facts-not-holes.md)
2. **Strip the page furniture** — folios, page fences, the printed dot-leader contents — and put a
   linked contents list in its place. Read the printed contents before deleting it: it is the
   source's own account of what it holds. [../lessons/page-furniture-is-not-content.md](../lessons/page-furniture-is-not-content.md)
3. **Rewrite the description.** The script derives it from the first lines of text, so a document
   that opens with a title block yields `"TRANSMISSION:"` or similar. The directory `index.md`
   row inherits it. Both are yours to replace, and the concept's `generated.at` moves with them.
4. **Rebuild what the converter could not carry** — tables, grids, stat blocks — by type, below.
5. **Fold the reconstruction back into place, and say what it cost.** Until the reconstructions are
   trusted, keep them apart from the verbatim in a marked section. Once they are, move each into the
   position the original occupied, strip the narration about how it was recovered, and re-generate the
   contents — then let `status: draft`, the cited asset and the log carry the part a reader can no
   longer read off the page.
   [../lessons/reconstructions-sit-where-the-original-sat.md](../lessons/reconstructions-sit-where-the-original-sat.md)
6. **Stage, then install.** Write the rewrite to a temp path and read it before it replaces the
   concept; with no VCS in the bundle, an in-place rewrite is final. Read the target *before*
   opening anything for write — `open(path, "w").write(... open(path).read() ...)` truncates the
   file before the read inside the same expression ever runs, and the concept is gone. Read it for structure, not
   just prose — run the checks below on the staged copy, because a formatting pass can break every
   table while leaving the sentences looking right.
7. **Validate** — `python3 scripts/validate.py` — and log the refine.

## By type

**Rulebooks, manuals, stat-block documents (PDF).** The payload is tables and stat blocks. The
converter flattens both: grids arrive as lines of text, and a grid that was drawn as an image
never arrives at all.
[../lessons/reconstructed-tables-come-from-layout.md](../lessons/reconstructed-tables-come-from-layout.md)
Recovery:

- Re-extract the page with a layout-preserving pass, `pypdf`'s
  `page.extract_text(extraction_mode="layout")`, which spaces text by its coordinates and
  separates columns the flat pass interleaves.
- Cut columns at a boundary derived from the page, never guessed: the end of the widest run of
  spaces, taken as the **minimum** across lines, because names sit flush with a column while
  labelled rows sit indented inside it. One boundary per page.
- Ask the page what drew it before guessing from line order: `scripts/import.py --audit --styles
  <file.pdf>` reports each typeface with its run count and x-extent. A font that carries short
  runs at one x is a label, one carrying sentences is prose, a dingbat is a box or a bullet.
  `--json` hands back every run with its page, y, x, font and size.
- Group runs that share a y: they are one line, split by kerning or a wrap (`Next` + `Omen`,
  `A f` + `amous`). Join on the horizontal gap — a few points is mid-word, wider is a space.
  Skipping this invents entries and halves words.
- Once blank lines are gone, bound a block by **vocabulary, not by whitespace**: harvest the known
  names, tags and terms from the bundle and cut at the first line outside that set. Paragraph
  breaks do not survive the flat pass, so a blank-line rule swallows the next paragraph.
- A split first word (`M artini`, `H ere`, `Th at`) is rejoined only at the **start of a
  paragraph**, and only when the joined form is a real word — `/usr/share/dict/words` is the
  test, but it is `web2` and misses coinages, so confirm proper nouns against the bundle's own
  spelling. Mid-paragraph the same rule turns *I now add* into *Inow add*. Note the split need
  not fall after the first letter, and both halves can be words: `fin` + `ally` passes a
  dictionary test while `Finally` is what the page says.
- Read ratings from the glyph run positionally — `^((?:[gc]\s+){4}[gc])` for five boxes — and
  count inside that match only. A substring count is poisoned by ordinary prose: *Aggressive*
  and *shotgun* each add a phantom die.
- Attribute before you transcribe. If two columns interleave such that a value cannot be tied to
  its owner, leave that field out and say so in the concept; an invented number in a stat block
  is worse than a gap. The key for "this was not recoverable" is `x-mkp-gap` in the frontmatter,
  naming what is missing and why — never a value guessed to fill the hole.
  [../lessons/gaps-are-facts-not-holes.md](../lessons/gaps-are-facts-not-holes.md)

**Scans.** No text layer: the script refuses loudly. Tier-3 OCR is the owner's call, run outside
the bundle, and its markdown comes back in through the same import path.

**Articles and URLs.** `trafilatura` strips boilerplate; what remains is prose, so the refine is
mostly structure — headings, and a summary that carries the claim. Check the citation URL still
resolves and note the fetch date.

**Office documents (docx, xlsx, pptx).** Tier 0 via zip+XML. A spreadsheet's tables usually
survive as cells; a deck's meaning lives in the speaker notes, which converters drop more often
than the slides.

**Structured markdown and code.** Headings survived, so `--by-heading` gives real sections and
the refine is typing and orienting prose rather than recovery.

## Checks that catch silent loss

- **Assert the counts.** Six tables of six rows, one concept per section: an `assert` in the
  parsing script fails loudly where eyeballing fails quietly.
- **Verify against a known quantity.** Reconstructed stats must behave like the people they
  describe — the doctor highest in Treat and Operate, the brute highest in Fight. A number that
  contradicts its own description means the parse is wrong, however plausible it looks.
- **Check that every table still renders.** A table is a block: rows must be adjacent, the
  delimiter must sit directly under its header, and a blank line must precede the first row. A
  spacing pass that tidies paragraphs will happily insert a blank after each row and turn the
  table into one-row paragraphs that render as pipes. After any formatting pass, scan the file
  for a `|` line whose predecessor is neither blank nor another `|` line.
- **Spot-check one block by eye** against the rendered page before writing the rest.
- **Measure the blast radius of a repair, not just its result.** A repair pass is a rewrite too.
  Before running one across a folder, run it on the worst file and compare line counts: a pass
  that removes emphasis must not shorten a line, and one that joins paragraphs must not swallow a
  section. If the volume changes by more than the repair accounts for, stop.
  [../lessons/repair-passes-are-not-safer-than-first-passes.md](../lessons/repair-passes-are-not-safer-than-first-passes.md)
- **Keep word-level passes out of identifiers.** Frontmatter keys, link targets and filenames are
  not prose: joining the source's line-break hyphens will happily rewrite `hard-boiled-stories.md`
  into a broken link. The link checker is what catches it, so run it after, not before.
