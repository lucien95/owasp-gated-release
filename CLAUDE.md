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
- Every diagram is a native Lucid document in the SignalDesk style:
  - white cards 230x90 with #9AA0A6 1px borders;
  - #E8A317 2px amber only for security controls and the signed-digest path;
  - #F2F3F5 panels with tab titles;
  - Inter;
  - connectors #5F6368;
  - runtime components as official project icons with a small caption below.
- SVG wherever SVG renders (GitHub, cloudwithlucien.com). A 2x PNG rendered from that
  SVG only where SVG is not supported (Medium, LinkedIn, social cards).
- Caption every diagram "Drawn in Lucidchart from the repository's … docs."
- Mermaid stays only as a collapsed text version.
- Lucid document: 47114e45-e0c5-4b1f-ac1f-9456b9e4de19
