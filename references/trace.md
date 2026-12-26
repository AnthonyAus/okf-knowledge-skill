# Trace: navigate the graph, never edit it

Three modes under one verb. Trace is strictly read-only — it answers why knowledge exists, what rests on it, and what is decaying; every repair is a separate consented action through [writing.md](writing.md).

## Modes

- **Provenance** — `trace <concept>`: why this exists. Its `sources[]` and footnote citations, the `x-mkp-session` thread it was born in, `generated`/`verified` history, and backwards along `superseded_by` chains.
- **Dependents** — who links to or cites this concept. Walk inbound edges through bodies and path fields, neighbors first, then transitive closure.
- **Health** — no target named, or `--health`: bundle-wide sweep. Expired `stale_after`, deprecated chains that resolve (or dead-end), unverified inventory oldest-first, orphan concepts with no inbound or outbound edges. Borrow `scan.py`'s filters rather than reinventing them:

```bash
python3 scripts/scan.py --stale
python3 scripts/scan.py --deprecated
python3 scripts/scan.py --unverified
```

## Output & discipline

Default output is a compact inline report: the concept up top, edges grouped by direction, trust signals beside each entry; structured `--json` edge lists on request for automation. Walking is agent-driven — frontmatter reads plus body-link following — which stays comfortable until the corpus outgrows eyeballing (~50 concepts), at which point revisit shipping a link-walking script.

Health findings **flag, never fix**: orphans listed without judgment calls, staleness never auto-pruned. End every report with suggested actions routed to the right verb (refine the stale concept, deprecate-with-stub, verify or drop the draft), executed only on owner approval.
