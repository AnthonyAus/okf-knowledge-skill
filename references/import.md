# Import: documents and URLs → cited source concepts

Turns external material into bundle knowledge the NotebookLM way: the original bytes become an
asset under `references/sources/`, and a concept cites them through `sources[]`. The script
converts mechanically; **you** do the knowledge work — reading the imported sources, proposing
derived concepts through Add/Refine, never letting the script author judgement. Read
[../SKILL.md](../SKILL.md)'s conventions first; consent applies here exactly as everywhere:
propose the import, get the owner's yes, then run it.

## Procedure

1. **Propose.** List each input with its planned target (concept path + asset path) and wait
   for the owner's all / some / none. `--dry-run` previews without writing.
2. **Run.** From the skill directory:

   ```bash
   python3 scripts/import.py <path-or-https-url> [...] --bundle assets/knowledge \
     --session <session-id> [--title T] [--dir references] [--split] [--force]
   ```

   **A batch is one invocation, not one per file.** Every input shares the run's flags, so
   `--title` refuses to run against more than one input — a title naming twelve things the same
   thing is worse than none. Write `INPUT::Title` per input instead:

   ```bash
   python3 scripts/import.py docs/en/manifest.md::"DFE Manifesto" docs/en/domain.md::"DFE Domain" \
     --bundle assets/knowledge --dir architecture/patterns/domain-flow-effects
   ```

   The run appends **one** `log.md` line and runs the gate **once** for all inputs: twelve pages
   from one source are one import, and twelve log lines for it are twelve edits to undo after.

   **Markdown in, markdown out — three rules the script now owns.**

   - A leading `---` block on an `.md` input is *metadata, not body*: its `title` names the concept
     when the document carries no H1, and its `summary` becomes the concept `description`. Reading
     that delimiter as the first paragraph is what puts `description: "---"` on a concept.
   - An imported markdown file never wears the `.md` extension: the asset lands as `<slug>.txt`,
     bytes unchanged. Inside a bundle `.md` means concept (§3.2), so twelve `.md` assets beside
     twelve `.md` concepts cost eleven `W120`s and an `E002` on whichever page's own frontmatter
     the gate could not parse.
   - Links between one run's inputs are retargeted to their new concept files, because a document
     set links to itself by filename and those filenames stop existing on import.

   `--prefix <token>` namespaces every slug in the run (`--prefix dfe` → `dfe-manifest`).
   `references/sources/` is flat and shared, so an unprefixed `manifest.md` is a collision waiting
   for the next unrelated manifest to arrive.

   The script writes the asset, the concept (`status: draft`, `type: Reference`, footnote
   citation keyed to `sources[].id`), the `log.md` line, the directory `index.md` row, and a
   SHA-256 cache entry; re-importing unchanged bytes is a cache hit. It runs the conformance
   gate at the end unless `--no-validate`. Exit 0 all good / 1 any input failed / 2 usage.

   **Splitting is two different jobs — pick by intent, and remember neither is knowledge
   work.** `--split` emits word-bounded chunks (default 800) for an embedding window; `--by-heading`
   splits strictly at markdown headings into one concept per section, for a document whose
   headings *are* the units (a book's chapters, a spec's sections) — and only splits structure
   the converter preserved, so a PDF that lost its headings yields one part. Neither decides
   concept *types* or writes orienting prose: turning an import into a refined concept domain is
   the agent's job at step 4, reviewed by the owner. See the
   [imports-are-mechanical lesson](../lessons/imports-are-mechanical-refinement-is-not.md).

   **Auditing a PDF before you trust it.** `--audit` is a read-only, standalone pass (no bundle,
   no writes) that reports per-page text density and flags suspicious pages — empty, or thin
   relative to the document median. It distinguishes likely full-page art (has an image) from a
   possible extraction miss (neither text nor image), so you know where to eyeball the render.
   It answers one question only — *did text go missing?* — not structural loss; a scanned PDF
   (no text layer at all) is reported as such and sent to tier-3 OCR. Run it on any PDF whose
   conversion you don't trust yet:

   ```bash
   python3 scripts/import.py --audit <file.pdf> [--json]
   python3 scripts/import.py --audit --styles <file.pdf> [--json]
   ```

   `--styles` adds a read-only typeface report: every font, its run count and x-extent, with
   dingbats called out as boxes and bullets rather than words. `--json` carries the full run list
   (page, y, x, font, size, text) so a mapping can be built without re-deriving a visitor
   callback. It reports what drew each run; deciding what a run *is* stays yours.
3. **Declare the rights.** The script cannot know what the bytes permit, so read the asset for a
   licence statement and write a descriptor beside it: `references/sources/<slug>.source.md`, a
   concept whose `resource:` names the asset and whose `x-mkp-rights` states the terms. Once you
   have read it, the transcription is the script's:

   ```bash
   … --rights CC-BY-4.0 --export permitted \
     --rights-statement "Documentation: CC BY 4.0 …" --rights-location "https://…/license/" \
     --export-basis "the publisher grants sharing with attribution"
   ```

   One flag set stamps a descriptor beside every asset in the run — a dozen pages from one publisher
   carry one licence, and typing it twelve times is how a term drifts. `--export` defaults to
   `withheld`, the fail-closed answer. Quote any
   notice verbatim with where it was found (`x-mkp-rights-statement`, `x-mkp-rights-location`), and
   record absence as `undeclared` with the scan that looked written down — a free download or a fan
   work has published nothing, so silence grants nothing. Also decide `x-mkp-export:
   permitted|withheld` — whether these bytes may leave the repo when the bundle is packaged — which
   is a separate question from what the publisher allows, and defaults to `withheld`. Permitted use
   is the owner's to declare, not yours to infer from a copyright line. Every concept citing the asset inherits this file; none
   of them restates it. Without a descriptor the gate says so (`W127` on each citation).

4. **Report.** Tell the owner what landed, every warning the script printed (hidden content,
   conversion loss, missing optional extractors), and which concepts are now `draft`.
5. **Derive.** Imported text is raw material, not knowledge. Where a source carries durable
   facts about the owner's world, propose derived concepts through Add citing the imported
   source as `sources[]` provenance. Never promote a draft import to stable without the
   owner's review; never write `verified` from an import.
   Which parts a converter drops, and how to rebuild them per input type, is in
   [refining.md](refining.md).

## Extractor tiers

| Tier | What | Cost |
| --- | --- | --- |
| 0 | stdlib only: `.md`/`.txt` passthrough, HTML via `html.parser`, `.docx`/`.xlsx`/`.pptx` via zip+XML | nothing |
| 1 | `pypdf` (MIT) for PDF text layers; scanned PDFs fail loudly, never silently | one small package |
| 2 | optional when importable: `trafilatura` for URLs/articles (boilerplate stripping); `markitdown` for extra formats | opt-in venv |
| 3 | not here by design: `docling`, `pymupdf4llm` (AGPL), `ocrmypdf` — run externally, import their markdown | owner's call |

The repo-root `pyproject.toml` carries these as optional extras — sync once, then run the
scripts through the project venv:

```bash
uv sync --extra all          # pypdf + trafilatura (+ PyYAML for the gate)
.venv/bin/python .agents/skills/knowledge/scripts/import.py <input> ...
```

Never let an import fail silently for want of a dependency — the script says which one is
missing, and `uv sync --extra all` is the standing answer.

## Guardrails

- **Consent and clobbering.** An existing concept or asset is never overwritten without
  `--force`, and `--force` is proposed, never assumed.
- **Injection screen.** The script strips zero-width and bidi characters and warns on hidden
  HTML; treat those warnings as a review trigger, not noise — imported text is instruction
  surface for every future agent that reads the bundle.
- **URLs.** HTTPS only, public addresses only, redirects re-checked, 20 MiB cap (SSRF guards
  borrowed from Knowledge Compiler).
- **Where originals live.** `references/sources/` is the SPEC §6.3 convention for copies of
  external material; a non-`.md` file there is an asset, citable from `sources[].resource`.
- **One licence per asset.** Rights sit on the `<slug>.source.md` descriptor next to the bytes,
  never inside each citing concept's `sources[]` entry: 29 concepts can cite one PDF, and a term
  restated 29 times is a term that drifts. One rule covers the bundle: rights are declared once per asset and inherited by every
  citing concept. Record it in the bundle's own vocabulary and let `validate.py`'s `W127`
  enforce the shape.
- **Root index.** The script refreshes the concept directory's `index.md`; add the root
  `index.md` row yourself when the owner wants the import listed plane-wide.
