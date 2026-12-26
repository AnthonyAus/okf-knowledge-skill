# Explore

Answer a question from the bundle, inline, with cited evidence. Read-only end to end: Explore never writes, fixes, or proposes bundle changes mid-query — repair is a separate consented act through the mutating verbs. Question-anchored retrieval lives here; concept-anchored sweeps (provenance, dependents, health) belong to [Trace](trace.md).

## Trust gate

Before trusting any `index.md`, run the integrity audit:

```bash
python3 scripts/links.py --json
```

Clean exit → indexes are trustworthy. Findings present → ignore the affected rows, fall through to the scan/grep rungs for that segment, and tell the owner about the rot. Never repair mid-query; offer maintenance afterward.

## The ladder

Climb one rung at a time; stop at the first that fully answers:

1. **Root `index.md`** — section headings plus one-line descriptions are a free map of the whole plane.
2. **`scripts/scan.py` filters** (`--grep`, `--tag`, `--type`) when the question names concepts, types, or tags, or the index is ambiguous.
3. **Raw grep** over frontmatter and prose when scan can't express the query.
4. **Targeted body reads** — open only the concepts that survived the funnel.

Concept-anchored "why does X exist / who rests on it" queries route out to Trace; if a query asks both halves, Explore answers its own and names the Trace verb for the rest.

## Semantic backends

Intent-phrased questions that exact filters can't reach may go through a semantic search backend first: whatever the session exposes that ranks markdown by meaning — the grepai CLI or its MCP tools, another indexed searcher. Backend availability is the environment's, never a dependency of this skill; with none installed the ladder stands alone.

A backend's hits are a ranked shortlist, never exhaustive recall: fold them into the targeted body reads as candidates, and the ladder's completeness check still governs the answer.

## Link following

Follow an internal link when the answer depends on the target's content (definitions, numbers, steps) or the target *is* the queried subject. Stop when anchor text plus the target's description already cover the need. External URL targets are citations: surface them, never fetch them. Default depth ≤2 hops; go past one hop only when hop-one content leaves something the answer needs unresolved.

## Budget

Prefer frontmatter and headings over full bodies; never read more than ~8 concept bodies per query without checking in; never load the whole bundle.

## Answer shape

Four sections, in order:

- **Answer** — concise, direct, first.
- **Concepts used** — each concept id with its trust signal (`status`, verification tier) beside it.
- **Evidence** — `sources[]` and footnote citations inline; external URLs as surfaced. General knowledge the agent contributed is labeled as such, never passed off as bundle-derived.
- **Gaps** — what the plane doesn't cover. Gaps become Add/introspect proposals later, under consent; Explore itself proposes nothing.

## Done when

The three-part completeness check passes — root index scanned, ≥1 structured filter run, every candidate home either read or explicitly excluded with a reason — AND the four-section answer has been delivered with cited evidence.
