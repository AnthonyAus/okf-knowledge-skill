---
name: knowledge
description: Maintain the OKF knowledge bundle at assets/knowledge. Record durable knowledge work surfaces as new concepts (add); evolve an existing concept with trust bookkeeping (refine); harvest qualifying knowledge from the current session into a proposal list (introspect); trace a concept's provenance and dependents or scan corpus health (trace); search the bundle and answer questions inline citing concept ids and evidence (explore); import documents and URLs as cited source concepts (import). Use when work produces decisions, conventions, gotchas, owner preferences, or durable facts about the owner's systems, interfaces, or processes — or when asked what the bundle knows, where a fact came from, to find what's recorded about a topic, or to bring a pdf, html, office document or URL into the bundle.
---

# Knowledge plane

`assets/knowledge/` in the repo this skill runs in holds one [OKF](https://okf.md) v0.3 bundle: durable knowledge as markdown concepts with YAML frontmatter, written by agents on owner consent, read by agents across sessions and by humans. The arbiter for every format question is the vendored [SPEC.md](spec/SPEC.md); cite its banner fetch date when writing from it. Vocabulary lives in the consuming repo's `GLOSSARY.md`, when it keeps one.

## Where the bundle is

Every script takes the bundle as an argument, and with no argument the same rule resolves it: the argument, then `$OKF_BUNDLE`, then `assets/knowledge` under the working directory, then the nearest ancestor of the working directory that holds `assets/knowledge/index.md`. `scripts/okf_paths.py` holds that one rule for all of them. A bundle that is not found is a usage error, never an empty result — an empty bundle is a different claim.

## Conventions every write obeys

**Layout.** Directory = domain. Entity domains at the bundle root: `system/<name>/`, `interface/<name>/`, `process/<name>/` with nested directories as stages. Topic directories (`decisions/`, `conventions/`, …) hold knowledge untied to one entity, and may nest inside an entity domain (`system/payments/decisions/`). Create directories lazily — never pre-built empty. Kebab-case slugs; stable over time. `index.md` and `log.md` are reserved at every level: listings and history, never concepts.

**Types.** Nine seed types: `Decision`, `Convention`, `Lesson`, `Preference`, `Playbook`, `Reference`, `System`, `Interface`, `Process`. A concept carries exactly one; the vocabulary grows consciously.

**Frontmatter baseline.** Required: `type`, `title`, `description`, `generated: {by: <product>/<model>, at: <RFC3339 UTC>}`. Recommended: `tags`. Outside claims get footnote citations whose labels equal `sources[].id`. `status` omitted means stable; use `draft` while thin, `deprecated` + `superseded_by` when replaced. `stale_after` only with a real expiry, never guessed. Repo extension keys live under `x-mkp-*`; `x-mkp-session` stamps the session a concept was born in. Verification entries appear only on the owner's explicit confirmation, by `human:<owner-id>` — the owner's own identity string, agreed once and reused. Never the legacy v0.1 `timestamp` key. An imported asset declares its rights once on a sibling descriptor `references/sources/<slug>.source.md`, keyed by the same path citations use through `sources[].resource`; citing concepts inherit and never restate, and an asset with no notice anywhere is `x-mkp-rights: undeclared`, never open, and each descriptor states `x-mkp-export: permitted|withheld` for packaging, where absent means withheld.

**Links.** Body links are standard markdown relative to the file; path fields carry a leading `/` (bundle root). Link forward only to concepts that exist or ship in the same run. Only the directory tree is hierarchy; links are untyped directed edges.

**Hygiene.** Every write appends a `log.md` line under a `## YYYY-MM-DD` heading (newest first) and refreshes each touched directory's `index.md`. The root `index.md` keeps its frontmatter (`okf_version`, `title`, `description`) through every regeneration.

**Consent.** One pattern everywhere: the agent proposes, the owner approves, then the write happens. Mutating verbs never commit unprompted.

## Verbs

- **Add** and **Refine** share one write path → [references/writing.md](references/writing.md)
- **Introspect** (harvest the live session) → [references/introspect.md](references/introspect.md)
- **Trace** (provenance, dependents, health) → [references/trace.md](references/trace.md)
- **Explore** (search-and-cite across the plane) → [references/explore.md](references/explore.md)
- **Import** (documents and URLs → cited source concepts) → [references/import.md](references/import.md)
  A batch is one invocation: `INPUT::Title` per input, `--prefix` to namespace slugs, and
  `--rights CC-BY-4.0 --export permitted --rights-statement … --rights-location …` to stamp a
  descriptor beside every asset. → [references/import.md](references/import.md)
  Refining an import — tables, stat blocks, scans — by input type → [references/refining.md](references/refining.md)
  The furniture pass itself is scripted → `scripts/refine.py` (preview by default, `--check` lints a file)
- **Lessons** (why the import and refine rules are the rules they are) → [lessons/index.md](lessons/index.md)

Reading one rule out of a large concept — the map first, then the slice — is **optional**, and
needs a build of the semantic layer, which is not part of this skill:

```bash
python3 scripts/sections.py list  --target process/onboarding
python3 scripts/sections.py slice --target process/onboarding --name "First week"
```

With no semantic layer installed the script names what is missing and exits, and every other
verb is unaffected. Where it is installed it is a wrapper over that layer's `section-v1`
reader, not a second parser: headings, spans and text come from the pinned
`bundle-structure` contract, so a change to how a heading is read changes it in one place.

After any mutating session, run the conformance gate and finish only on zero errors:

```bash
python3 scripts/validate.py
```

## Keeping the vendored spec current

The copy at [spec/SPEC.md](spec/SPEC.md) is banner-stamped with its source, date and version. The upstream guide is not vendored here; refetch it alongside when a resync needs it. Resync is refetch → diff → owner approval, never silent; surface upstream version bumps loudly with their migration implications. When the banner is older than six months, offer a resync before writing concepts from it.
