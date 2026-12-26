# Add & Refine: one write path

Both verbs end at the same place — a conformant concept plus hygiene — and differ only in whether the file exists yet. Read [../SKILL.md](../SKILL.md)'s conventions first; this file is the procedure.

## Add

1. **Propose.** Present candidates as a table — Type · Title · one-line Description · Target path — and wait for the owner's all / some / none. Auto-writes never happen.
2. **Place.** Entity-specific knowledge goes inside its entity domain (`system/<name>/…`, optionally in topic subdirs); everything else goes to a top-level topic directory. Lazily create directories; pick kebab-case slugs. Check the bundle *and* the repo's `GLOSSARY.md`, when it keeps one, first: if the knowledge already has a home, amend instead of adding (dedupe beats duplicate).
3. **Write.** Frontmatter per the baseline (required four, `x-mkp-session` stamp of the current session id). Body: one-to-three orienting paragraphs, then structural headings as applicable. Footnote-cite outside claims against `sources[]` entries with stable ids.
4. **Hygiene.** Append the `log.md` line; refresh touched `index.md` files; run the validator gate. Done when validation reports zero errors and the owner sees what changed.

## Refine

1. **Classify the edit** before touching the file:
   - *Format-only* (typos, link repair, restructuring): fix silently; `generated` stays.
   - *Meaning change*: bump `generated: {by, at}`, and tell the owner the concept has left its human-reviewed tier until they verify again.
2. **Keep what you don't own**: unknown keys (every `x-mkp-*`), the full `verified` history, human-written prose. Rewrite only what changed.
3. **Replace or rename** is not a refine: write the new concept through Add, leave the old file as a forwarding stub (`status: deprecated`, `superseded_by` → new path, reason in the body), and carry `generated`/`verified` values untouched to the new location.
4. **Verification stays separate**: approving wording is not attesting truth. Record `verified: [{by: human:<owner-id>, at}]` only when the owner explicitly says to verify.
5. **Hygiene as above**: log line, index refresh, validator gate. Then run `python3 scripts/links.py --json` read-only and report any rot found in or around the touched files; repairs stay separate consented acts.
