# A repair pass is not safer than a first pass

The damage a bad conversion leaves is real, but the pass written to fix it is a rewrite too, and
it lands on the same plane with no VCS underneath. Two repair passes on the Technoir bundle each
destroyed more than they repaired.

- **Removing emphasis is not removing text.** A pass that un-bolds a false term wrote
  `'- ' + gloss` and dropped the term with the markup. 153 bullets lost their first word:
  `- **Keep** — coming back.` became `- coming back.`, and "Keep" went with the asterisks.
  Un-formatting keeps every character and changes only the marks around them. If a repair makes
  a line *shorter* than it was, something was deleted, and that is a bug even when the result
  still reads like English.
- **A blanket join merges whole sections.** To reunite bullets with their wrapped tails, one pass
  joined any paragraph following a `- **Term** — ` item to it. On the chapters where those items
  really were definition lists that is right; on a chapter whose bullets are prose prompts it
  swallowed six node-type sections each — a bullet grew to 1,300 characters with `CONNECTIONS`,
  `EVENTS`, `THREATS` and their paragraphs absorbed inside it. Scope a join to the structure it
  is meant to repair, and check the blast radius on the worst file before running it on the rest.
- **When a heuristic is ambiguous, the source settles it.** 122 of the 153 dropped words were
  recovered by matching each damaged line against the source's own bullet lines: the source line
  minus its first word is a *prefix* of the damaged line, so the missing word is the source's.
  Suffix matching found almost nothing — the markdown line holds reflowed text while the source
  line is truncated mid-sentence. Match on the side that is short.

- **A word-level pass reaches into identifiers.** Joining the source's line-break hyphens
  (`circum- stances` → `circumstances`) also rewrote `hard-boiled-stories.md` to
  `hardboiled-stories.md` in a link target, and the book's own prose spells it unhyphenated, so
  the replacement looked right in isolation. It broke one link and desynced the index row. Run
  these passes over prose only — frontmatter, link targets and file names are identifiers, and a
  conformance gate that checks links is what catches it.
- **A hyphen at a line end is not always a hyphen to delete.** The book hyphenates both long
  words (`nanocon- struction` → `nanoconstruction`) and real compounds (`spring- loaded` →
  `spring-loaded`, which the source also prints whole mid-line). The test is the source: a pair
  that appears hyphenated mid-line is a compound, keep the hyphen; one that only ever breaks at
  the line end is a long word, remove it. A dictionary cannot make this call — it holds both
  spellings of `hardboiled` and neither of `stealthsuit`.

The count is the tell in both cases. 153 un-bolded, 320 lines lost to joins, 1,300-character
bullets: a repair that changes volume by more than the repair accounts for has created new
damage, and the pass should stop rather than continue down the folder.

*Where this came from: two same-day repair passes over the Technoir rulebook concepts, both of
which the owner's questions surfaced — a favour line that ended mid-sentence, and a henchman
formatted unlike the heavies above it.*
