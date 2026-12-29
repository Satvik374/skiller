# skiller

Skills I use with coding agents. Each folder contains a `SKILL.md`.

- [backend-cloner](backend-cloner/SKILL.md) — Rebuild a backend and API from observed client-server traffic.
- [desktop-ui-cloner](desktop-ui-cloner/SKILL.md) — Pixel-faithful clone of a desktop app's UI, from screenshots only.
- [frontend-cloner](frontend-cloner/SKILL.md) — Pixel-level clone of a website from what the browser renders.
- [game-builder](game-builder/SKILL.md) — 3D browser games with authored assets and AAA-grade polish.
- [prompt-engineering](prompt-engineering/SKILL.md) — Write, diagnose and improve prompts for agents and LLMs.
- [small-model-coding](small-model-coding/SKILL.md) — Make small (≤14B) models code reliably: harness, data, distillation, RLVR, evals.

## Validating

`tools/validate_skills.py` (stdlib only) checks every skill: frontmatter
name/description, that every `references/` and `scripts/` path a SKILL.md
points at exists, local links, Python scripts compile, no credential-shaped
strings, and that this README catalogues every skill. Run it before
committing a skill change:

```bash
python3 tools/validate_skills.py          # add --strict to fail on warnings
python3 -m unittest discover -s tools     # validator tests
```
