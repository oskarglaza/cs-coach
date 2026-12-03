# Handover: planning → build

*2 December 2026 · from the planning session (claude.ai project "CS2 coach") to Claude Code*

This repo is empty apart from these docs. Read this file, then `docs/product-vision.md` (v0.4), then `CLAUDE.md`. The vision says **what and why**; this file holds the **decisions, their rationale, and what to do first**. The decisions now live in `docs/adr/`.

## Context in one paragraph

CS2 Coach is a local-first, open-source tool that parses a player's own CS2 demos, compares them against the other nine players in their lobbies (same Premier rating range), and pushes one prioritised, actionable weekly focus with drills and specific rounds to rewatch. The author is a data engineer (strong Python and SQL, new to dbt) and a newer CS2 player. He plays **natively on Fedora** in **Premier with a visible rating**. The first user is him; next are gamer friends, mostly on **Windows** and **not engineers**; a public release may follow. The code is public on his real-name GitHub from day one, so it doubles as a portfolio piece, but **fit for the end user beats CV value** whenever the two conflict.

## Decision log

Moved to [`docs/adr/`](adr/README.md) on 3 December 2026. ADRs 0001–0020 correspond to D1–D20; amendments from the Phase 0 spike are in 0008 and 0010, and 0021 adds the 4 s trade window. The ADRs are now the source of truth; references to "D*n*" elsewhere mean ADR 00*nn*.

## Candidate MVP metrics (validate in Phase 0)

Tier A: straightforward from events. Tier B: needs player properties at a tick. Tier C: needs visibility; post-MVP unless the spike shows it's easy.

| Metric | Kind | Tier | Notes |
|---|---|---|---|
| ADR | continuous | A | Validation anchor vs CS Demo Manager and Leetify |
| KAST % | rate | A | Validation anchor |
| Opening duel attempts and win rate (by side) | rate | A | First kill of the round |
| Traded-death rate (your deaths avenged within 4 s; 4 s reproduces Leetify, see spike 0001) | rate | A | Untraded deaths ≈ needless deaths |
| Trade-kill rate (teammate deaths you avenged within 4 s) | rate | A | |
| Deaths while at man advantage | rate | A | Uses the D13 round state |
| Utility thrown per round, by type | continuous | A | |
| Utility damage per round (HE + fire) | continuous | A | |
| Enemies flashed per flash; team flashes | continuous | A | From blind events |
| Flash assists | continuous | A | |
| Headshot % | rate | A | |
| Unused utility at death | rate | B | Inventory at the death tick |
| Shooting while moving (rifle shots above a speed threshold) | rate | B | Velocity at `weapon_fire`; very beginner-relevant |
| Buy discipline (buy type out of sync with team) | rate | B | From purchases and round economy |
| Time-to-damage after first sighting | continuous | C | Needs spotted/visibility data |
| Crosshair placement | continuous | C | Needs view angles + enemy positions |

## Phase 0 — spike gates

Do these on 5–10 of the author's own Premier demos, as scripts in `spikes/`, with results written to `docs/spikes/0001-feasibility.md`. Each gate needs an explicit pass/fail.

- **G1 — Rating in the demo.** For Premier demos, does `rank` hold each player's CS Rating for all 10 players? What value does `comp_rank_type` take for Premier vs other modes? What do unrated or hidden players show? Does it reflect the pre-match rating? Compare against the in-game scoreboard. *If it fails:* stop and report; the fallback is the user's own rating from config plus Leetify enrichment moving into the MVP, and that needs a decision from the author.
- **G2 — Sizes and speed.** Demo size on disk, parse time and peak memory per demo on the author's machine, Parquet size per demo, `.dem.zst` compression ratio. Feeds D8.
- **G3 — Metric feasibility.** For each Tier A/B metric: computable? Edge cases (warm-up, overtime, disconnects, team switch at half-time, bots)? ADR and KAST within a small tolerance of CS Demo Manager and/or Leetify for the same matches?
- **G4 — One real question.** "When do I die untraded?", answered for the author across the sample, as a first taste of the coach.

Also record the raw schema the spike ended up needing; it becomes the Phase 1 data contract.

## First Claude Code session: suggested order

1. Read the three docs. Ask the author for anything missing (e.g. the GitHub repo name, if he wants something other than `cs-coach`).
2. Scaffold: `git init`; `uv init --package` with `src/` layout; `pyproject.toml` with dependency groups; MIT `LICENSE` (the author's name); `.gitignore` covering D18 (`*.dem`, `*.dem.zst`, `*.parquet`, `*.duckdb`, `scratch/`, `.env`, `config.toml` outside `docs/`); pre-commit (ruff, basedpyright, end-of-file and whitespace fixers, a check blocking files over 1 MB); GitHub Actions CI (lint, type-check, test; Ubuntu + Windows × 3.12/3.13); a minimal README (what it is, status: pre-alpha).
3. Split D1–D20 into ADRs in `docs/adr/` (short format: context, decision, consequences, revisit-if), plus `0000-record-architecture-decisions.md`. Then replace the decision log here with a pointer to the ADRs.
4. Start Phase 0. The author downloads 5–10 recent Premier demos in CS2 (Watch → Your Matches → Download) and confirms where they landed.
5. Don't push to GitHub or create the remote without the author's go-ahead.

## Still open (not blocking Phase 0–3)

- Automatic demo download that friends can set up (share codes + game authentication code; cs-demo-downloader-style approaches need a secondary Steam account). Phase 4.
- Windows install path for friends: one-line `uv`-based installer vs packaged executable (PyInstaller/Nuitka). Phase 5. The D2 wheel rule keeps both options open.
- Public name: is "CS2" in the name acceptable under Valve's trademark guidelines before public release? "Leetify" must not be in the name.
- Show archive disk usage to the user (always, or only when free space is low or the archive is large). Low priority; from spike 0001.
- Tuning: kernel bandwidth, "bracket above" offset, display thresholds, session gap, focus-switch rules. Tune on real data in Phase 3.
