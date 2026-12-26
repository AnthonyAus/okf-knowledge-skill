# knowledge

An agent skill that maintains an [OKF](https://okf.md) v0.3 knowledge bundle: markdown
concepts with YAML frontmatter, written by agents under owner consent, read by agents across
sessions and by humans.

Six verbs — **add**, **refine**, **introspect**, **trace**, **explore**, **import** — and the
conventions that keep a bundle readable a year later: one home per fact, trust recorded rather
than asserted, rights declared once and inherited, every mutating write consented.

## Install

Drop this folder into your repo, or into `~/.agents/skills/` to make it available everywhere:

```bash
git clone https://github.com/AnthonyAus/okf-knowledge-skill .agents/skills/knowledge
```

The folder name is the skill name: `.agents/skills/knowledge/SKILL.md` is what an agent loads.

## Requirements

- **A bundle.** The skill operates on `assets/knowledge` in the repo it runs in. Every script
  takes the bundle as an argument; with no argument it resolves `assets/knowledge` from
  `$OKF_BUNDLE`, the working directory, or its ancestors (`scripts/okf_paths.py`). There is no
  bundle in this repo — this repo is the skill, not a plane.
- **Python 3.10+, stdlib only.** No pip install, no lockfile.
- **The spec.** [`spec/SPEC.md`](spec/SPEC.md) is vendored and banner-stamped. It is the arbiter
  for every format question; the skill cites its banner fetch date when writing from it.

Optional: `scripts/sections.py` reads a slice of one concept instead of a whole file, through
the semantic layer's `section-v1` reader. That layer is a **separate project** and is not a
dependency of anything else here — without it the script reports what is missing and exits, and
the plain search ladder stands alone.

## Layout

```
SKILL.md            the agent-facing contract: conventions and the six verbs
references/         one document per verb, plus refining.md for import repair
spec/SPEC.md        vendored OKF v0.3, the arbiter for format questions
scripts/            import, validate, links, scan, refine, sections, okf_paths
lessons/            why the import and refine rules are the rules they are
```

The gate after any mutating session is `python3 scripts/validate.py`, and a session is not
finished until it reports zero errors.

## Licence

No licence file yet. Until one is added, all rights are reserved.
