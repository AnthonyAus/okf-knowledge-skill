# Page furniture is not content

A printed page carries furniture: folio numbers, running heads, a contents block with dot leaders
and page numbers. None of it is the document, and every piece of it survives a verbatim conversion
as noise — except the contents block, which is the one piece worth *reading before you delete it*.

The Frankfurt Main Cityplex Transmission arrived with 16 `## Page N` fences, 16 orphan folio lines
(` 4`, `10`) and a printed contents block pointing at pages 3, 8, 9 and 10–15. Left in, it reads as
a scan of a scan. Removed by a mechanical pass, it became:

- **Read the printed contents first.** It is the source's own list of what it contains, so it is
  the completeness check for the import — the one that finds the section that never converted, or
  the table that was an image. Compare it against the headings that exist before removing it.
- **Then remove the furniture in one pass, not by hand.** Page fences, folio-only lines, dot-leader
  entries: three regexes, and a script that counts what it removed. A number you can assert is a
  number you cannot get subtly wrong; 16 pages in, 16 folios out, 8 dot-leader lines, 11 titles
  promoted.
- **Page numbers point somewhere a markdown reader will never go.** They describe the PDF, not the
  concept. The asset stays cited in frontmatter; the numbers go.
- **Promote the printed titles to real headings, then generate the contents from them.** The
  furniture's replacement is a linked list of the document's own headings — built by walking the
  file and slugging the titles, never typed by hand, so it cannot drift from what follows it.
  Capitalised section titles that arrived as plain lines (`EXPOSITION`, `Objects`) are what the
  links need to attach to.
- **A bullet that survives as a control byte is still a bullet.** A Wingdings marker the extractor
  cannot map arrives as `\x80` in front of the line it belonged to. It is not noise to delete: it
  says the line was a list item, and the term before the verb was set apart. Convert it — `\x80
  Chop: Sell you…` becomes `- **Chop** — Sell you…` — and the definition list comes back. Count
  them first and split the total by where they sit: bullets inside a printed "IN THIS CHAPTER"
  block go with the block, bullets in the body are content waiting to be a list.
- **Leave the body alone.** Furniture out, wording untouched, verbatim still verbatim. The pass is
  structural, and a reader who diffs it should see headings move and nothing be rewritten.

The trade, said out loud: page fences are how you find a passage in the source again. Dropping them
costs that, and the way back is the cited asset — so keep the wording exact enough that a search
still lands on the sentence.

*Where this came from: the Frankfurt Main Cityplex Transmission, whose printed contents listed eight
sections and whose master table was an image that never converted.*
