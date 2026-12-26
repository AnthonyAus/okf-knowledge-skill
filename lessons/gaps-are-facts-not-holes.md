# A gap in the source is a fact, not a hole to fill

The completeness check tells you a section exists. It does not tell you the section is *populated*,
and the difference is the whole job.

The three sample transmissions in the Technoir rulebook looked exactly like the Frankfurt one that
had just been rebuilt — same sixteen pages, same six connections, same master table heading. Two
fields turned out not to exist:

- **Verb ratings were blank on every connection and every threat.** Not mis-extracted, not in a
  font `pypdf` failed to map: the page's form XObjects held only decoration, and the rating area
  was empty in the source. Six connections × nine verbs × three transmissions is fifty-four
  invented numbers waiting to happen.
- **The master tables printed three columns per row, not six.** Half the table simply is not in
  this document. Reconstructing "six" anyway would have produced a roll table that cannot roll.

What to do instead:

- **Open the page before you rebuild the field.** Three answers, three different jobs: the value is
  in the text layer (rebuild it), it is in a form XObject or an image (recover it, or say you
  cannot), it is not there at all (record it and move on). Guessing is the fourth answer, and the
  only one that produces a wrong document that looks right.
- **The shape of the table is part of the source.** A three-column grid rolls `1d3`, not `1d6`.
  Writing the instruction the *other* transmissions use is a fabrication dressed as a convenience.
- **Record the gap where it still binds.** Not in the body — the document reads clean — but in the
  concept's frontmatter, where a search or a trace still surfaces it:
  `x-mkp-gap: "connection verb ratings are not printed in the source PDF; the master table shows
  three of six columns"`. The log carries the same note for anyone reading the history.
- **A blank you report is worth more than a value you invent.** The next person with the printed
  book, or a better PDF, fills the gap once and correctly. Your invention fills it wrong and
  permanently, and the document now argues with its own source.

The trap is that absence reads as failure. It isn't: an empty rating box in a published transmission
is information about the transmission.

*Where this came from: rebuilding Los Angeles Sprawl, Singapore Sling and Kilimanjaro Ring from the
Technoir rulebook, where the same pipeline that rebuilt Frankfurt's tables met fields that were
never there.*
