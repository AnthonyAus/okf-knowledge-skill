# Reconstructed tables come from layout, not substrings

A flat PDF conversion is lossless-looking and still unusable. The Frankfurt Main Cityplex
Transmission imported cleanly and carried no usable tables: its master table was an image and
never arrived, its six leads tables arrived as flat lines, and its threat stat blocks — set in two
columns — arrived interleaved, each heavy's rows fused with its neighbour's. Nothing was
corrupted. Everything was quietly wrong in the way a verbatim conversion allows.

What recovered it, in the order it matters:

- **A layout pass, not a better regex.** `pypdf`'s `extract_text(extraction_mode="layout")` spaces
  text by its coordinates and separates the columns the flat pass fuses. Once the columns are
  separate, the parsing problem is ordinary.
- **Boundaries derived from the page.** Cut columns at the end of the widest run of spaces, taken
  as the *minimum* across lines: names sit flush with a column while labelled rows sit indented
  inside it, so one fixed offset is wrong for half the lines.
- **Glyphs matched positionally.** Rating boxes were `g` (filled) and `c` (empty), so a substring
  count of `g` is poisoned by prose — *Aggressive* and *shotgun* each donated a phantom die, and
  two attempts at this parse were confidently wrong before either was checked. Match the box run
  (`^((?:[gc]\s+){4}[gc])`) and count inside the match.
- **A known quantity.** The reconstructed ratings had to behave like the people they described:
  the airport clinician highest in Treat and Operate, the gang pack leader highest in Fight. That
  check catches what plausibility cannot.
- **Assertions on counts.** Six leads tables of six rows each, one block per name: an `assert`
  fails loudly where an eyeball fails quietly.
- **When two columns hold the same kind of thing, position is the only thing that separates them.**
  The nine verbs' adjectives arrived as `Eager Confused`, `Supported Embarrassed` — every word
  intact, and the one fact that mattered gone, because nothing in the text says which column is
  *Pushed* and which is *Outpaced*. Recovery: collect the cell start-columns across the page,
  cluster them into two, and assign each token to the nearest. The words were never the problem;
  their geometry was.
- **A vocabulary from elsewhere in the bundle resolves what the page cannot.** Line-break hyphens
  joined three ways: `scat-`/`tershot` → `scattershot`, `shot-`/`gun` → `shotgun`, but
  `nerve-`/`linked` → `nerve-linked`. The tie-break is the tag glossary in another concept — keep
  the hyphen when the joined token is a term the game actually uses, drop it otherwise. Know your
  bundle's vocabulary before you guess at a fragment.
- **Typeface is structure, and it is cheaper than geometry.** `pypdf`'s visitor hands back the font
  dictionary with every run, and the subset prefix (`EAAAAA+`) is noise: what is left says what the
  run *is*. In the Frankfurt transmission, `LiberationSerif-Bold` is always a node name,
  `-Italic` always a gloss, `EuroCaps` a section head, `Webdings` a rating box, a Wingdings `X` a
  tag bullet. One pass over the fonts recovers the name/description boundary that position alone
  had to infer — and it is how you learn that a document's "list" is really a two-column table
  wearing a single column.
- **Runs sharing a y are one line.** `Next` + `Omen` and `A f` + `amous` arrive as separate
  show-text operations at the same height: a wrapped or kerning-split line, not two items. Group by
  y, then join on the horizontal gap — a gap under a few points is mid-word, anything wider is a
  space. Skipping this splits one location into two and invents a seventh entry.
- **Order runs by stream position, never by font.** Two runs at the same x — an italic word and
  the comma that follows it — are emitted in content-stream order. Sorting the line by
  `(x, font)` reorders them and turns "alert, patient, or protective" into "alert patient ,
  protective". Sort by x alone and let the sort stay stable.
- **Strip the subset prefix before matching a typeface.** A visitor hands back
  `/YQGWBO+BradleyHandITCTTBold`, not the family name. A `startswith` test against the family
  silently matches nothing and the block comes out empty — which reads as "the source has no
  such section" rather than as a bug.
- **Bound a block by its vocabulary, not by blank lines.** When paragraph breaks were lost in an
  earlier pass, "collect until blank" swallows the next paragraph and half the document ends up
  inside one table. Each block kind has a known vocabulary — program names, tag words, favour
  names — so collect while the line is in that vocabulary and stop at the first line that is not.
- **A figure's labels arrive glued to the prose.** A diagram's node names are text runs on the
  page, so a flat extraction appends them to whichever sentence they sat beside. The tell is a run
  of three or more capitalised names with no verb after a finished sentence. Split it against a
  vocabulary of the names the document already knows, and mark it — `*Nodes on the map:* …` — rather
  than letting it read as prose. Nine such runs in one chapter's worked examples, and each run is
  longer than the last because the map is filling up.
- **A split first letter is typesetting, not text.** A line arriving as " Th e table" or
  " A nother" had its initial set separately. Rejoin it only at the start of a paragraph and
  only when the joined form is a real word: the same rule applied mid-paragraph would turn
  "I now add" into "Inow add". A system word list settles it. Two caveats learned the hard way:
  the split does not always fall after the first letter ("Fin ally", "M artini"), and the
  dictionary test alone skips it when the fragment is itself a word ("fin" + "ally"), so count the
  suspects by eye before trusting the detector.
- **Find the tabular pages before deciding which concepts need work.** Score every source page by
  how many of its lines carry three or more separated cells, sort, and map the high scorers back
  through the page-to-concept ranges. That is how the three sample transmissions and the verb
  pages turned up as the only places worth parsing — a grep for "table" would have found nothing,
  because a table is not a word.

The generalisation: when a conversion is lossy, recovery is measured against the source's
*structure* — its table of contents, its column geometry, its own descriptions — never against how
the output reads. And what cannot be attributed reliably is left out and said to be missing,
because an invented number in a stat block is worse than a gap.

The procedure this feeds is [../references/refining.md](../references/refining.md); the boundary
it illustrates is [imports-are-mechanical-refinement-is-not.md](imports-are-mechanical-refinement-is-not.md).

*Where this came from: rebuilding the tables of the Frankfurt Main Cityplex Transmission in the
owner's knowledge plane, after its import landed verbatim and still unrunnable — and the same
pass over the rulebook's three sample transmissions and its verb table.*
