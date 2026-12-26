# Imports are mechanical; refinement is not

`scripts/import.py` did its job exactly on the Technoir rulebook: 214 pages in, one verbatim,
page-fenced source concept citing the original asset, out. Everything that made it *knowledge* —
19 chapter-aligned concepts, `Process` vs `Reference` typing, orienting paragraphs, a derived
synthesis — was done by the agent afterwards, by hand.

That boundary has five practical edges:

- **Do not reach for `--split` on a book.** `--split` produces word-bounded chunks (default 800
  words) for an embedding window; on a 214-page book it yields ~340 arbitrary fragments, not
  concepts. It was never meant to find chapters. For a document whose headings *are* the natural
  units, use `--by-heading` — it splits strictly at markdown headings into one concept per
  section, with a heading-path title and a citation to the same source. Even so it only splits
  what the converter preserved: a PDF whose headings were lost in export (InDesign, no tag
  structure) yields one part, because no converter recovers structure that isn't there.
- **Concept count and type are judgement, so they stay with the agent.** Baking chapter detection
  into the script means guessing structure — running heads, fold-outs, folio offsets — which is
  exactly the fragility a mechanical tool should refuse. The script converts; the agent decides
  what the material *is*.
- **The description is boilerplate until you replace it.** The script derives it from the
  document's opening lines, so a file that starts with a title block yields something like
  `"TRANSMISSION:"` — and the directory's `index.md` row inherits the same string. Both are
  refine-time work, and the concept's `generated.at` moves with them.
- **Reconcile against the source's table of contents.** A grid drawn as an image converts to
  nothing at all, silently; the only check that finds the hole is comparing what the document
  promises to what landed. What gets rebuilt afterwards is marked as reconstruction and kept
  apart from the verbatim text — see [reconstructed-tables-come-from-layout.md](reconstructed-tables-come-from-layout.md).

- **A mechanical pass is reversible only if something remembers the original.** There is no VCS in
  the knowledge plane, so a rewrite that touches a concept in place is final. Three sample
  transmissions were overwritten before a parse bug surfaced, and the only reason the work survived
  was that the source PDF was intact and could be re-parsed. Stage the output to a temp path, read
  it, then move it over — the script that writes and the script that installs are not the same
  decision. Reading the staged copy is not enough: an eye skimmed for prose misses a formatting
  pass that separated every row of a table. Run the structural checks on the staged copy, the same
  ones in [../references/refining.md](../references/refining.md), before installing. And read the
  target *before* opening it for write: `open(path, "w").write(... open(path).read() ...)` truncates
  the file before the read inside the same expression ever runs, and the concept is gone.

Rule: treat `import.py` as a converter to a single cited source, `--by-heading` as a
structure-preserving splitter for already-structured input, and any multi-concept refinement as
agent work reviewed by the owner. Never let a flag imply knowledge work it cannot do.

*Where this came from: the Technoir rulebook import and its refine into 21 concepts, and the
Frankfurt Main Cityplex Transmission import, both in the owner's knowledge plane.*
