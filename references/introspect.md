# Introspect: harvest the live session

Source is the live session context while it runs. Stamp every born concept `x-mkp-session` with the current session id; external file URIs never enter frontmatter.

## Capture bar

Qualifies: decisions made, conventions agreed, gotchas learned, owner preferences or corrections, durable facts about a System, Interface, or Process.

Left behind: task mechanics, ephemeral state, anything the bundle or the repo's `GLOSSARY.md` already says, speculation, and implementation detail that belongs in code or tickets.

Few and high-value. At most **seven proposals per invocation**; when a session yields more, merge related items into coherent concepts instead of raising the ceiling. Thin-but-durable knowledge seeds immediately as `status: draft` — substance arrives later; drafts are what the status field is for. Source pointers fold into the relevant Reference concept; the Lesson bucket stays for hard-won gotchas.

## Procedure

1. **Dedupe first.** Scan the bundle (root `index.md`, then frontmatter greps or `scan.py --grep/--tag/--type`) and the repo's `GLOSSARY.md`, when present, for existing homes; a semantic backend, when the session has one, ranks near-duplicate candidates too (see Explore's [semantic backends](explore.md#semantic-backends)). Amendments to existing concepts follow [writing.md](writing.md)'s refine rules — meaning-change bookkeeping included — not near-duplicate files.
2. **Present** survivors as the proposal table: Type · Title · one-line Description · Target path. Targets scan down one column because that is what approval checks.
3. **Consent.** Owner picks all / some / none. Write approved rows through [writing.md](writing.md)'s add path with the session stamp. Concepts start unverified; `status: draft` carries uncertainty — no confidence keys of our own invention.
4. **Done** when the approved set is written and validated, or nothing was (a clean rejection is a valid outcome).
