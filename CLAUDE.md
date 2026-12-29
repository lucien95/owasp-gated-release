# CLAUDE.md — working rules for this repo

This repo is a deliberately vulnerable FastAPI/Postgres API on a local kind
cluster ($0), gated chapter by chapter (Ch 0–10). It is a public portfolio
lab. Accuracy of every public claim matters more than speed.

## Git workflow (main is locked by ruleset `protect-main`)
- Never push to `main`. Always: new branch → commit → push → `gh pr create`.
- Required checks: `gates`, `secrets`, `zizmor`. Do not merge; the maintainer merges.
- Never use `--no-verify`, never force-push, never rewrite pushed history.
- Never edit repo settings, rulesets, releases, tags or visibility.
- Workflow files in `.github/workflows/` must keep actions pinned to full commit SHAs
  and `persist-credentials: false`; zizmor must stay at 0 findings.

## Commands you hand to the maintainer
- One command per code block. Real values only — never `<placeholder>` text.
- No `!` inside double quotes (zsh history expansion).

## Public-claim rules
- Lab only. Never write "production-grade"; use "production-oriented reference implementation".
- Numbers must come from `docs/evidence/`. Alert timing wording is
  "within about two minutes (91–131 s over three drills)".
- Label simulated attacks, synthetic traffic and lab results as such.
- No employer names, internal details or metrics anywhere. No secrets,
  tokens, personal contact details or résumé data in commits.

## Content
- Canonical source for articles is the GitHub chapter page in `docs/learn/`.
- Medium drafts live in `docs/medium/`; built paste-ready files go in
  `build/medium/` (git-ignored). Nobody publishes from here — the maintainer
  imports and schedules on Medium by hand.
- `media/` is git-ignored (videos, thumbnails). Never commit it.

## Diagrams
- Source of truth: Mermaid in `docs/architecture/README.md` (GitHub renders it).
- Lucid documents are presentation copies for articles and video:
  1. System context — 6cfa1632-9b05-47ba-b99e-f2fb8f162100
  2. Release path — f2e2dfbe-240c-45a9-842a-b28742f70599
  3. Trust boundaries — cf59f762-8e2c-4014-bbd9-62862b322e83
  4. Monitoring loop — check Lucid before creating (may already exist)
- When the Mermaid changes, update the Lucid copy and the exported PNG together.
