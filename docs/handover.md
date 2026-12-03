# Handover: planning → build

*2 December 2026 · from the planning session (claude.ai project "CS2 coach") to Claude Code*

This repo is empty apart from these docs. Read this file, then `docs/product-vision.md` (v0.4), then `CLAUDE.md`. The vision says **what and why**; this file holds the **decisions, their rationale, and what to do first**. Until the decisions are split into ADRs (first task below), this file is their source of truth.

## Context in one paragraph

CS2 Coach is a local-first, open-source tool that parses a player's own CS2 demos, compares them against the other nine players in their lobbies (same Premier rating range), and pushes one prioritised, actionable weekly focus with drills and specific rounds to rewatch. The author, Azulu, is a data engineer (strong Python and SQL, new to dbt) and a newer CS2 player. He plays **natively on Fedora** in **Premier with a visible rating**. The first user is him; next are gamer friends, mostly on **Windows** and **not engineers**; a public release may follow. The code is public on his real-name GitHub from day one, so it doubles as a portfolio piece, but **fit for the end user beats CV value** whenever the two conflict.

## Decision log

Each decision becomes one ADR (`docs/adr/NNNN-title.md`). "Revisit if" is the condition under which reopening it is legitimate.

### D1 — Platforms
**Decision.** Windows is the primary user platform; Linux is supported (the author's platform); macOS is not a target (CS2 has no macOS client). CI runs on `ubuntu-latest` and `windows-latest` from the first commit.
**Why.** Friends are on Windows; the author is on Fedora. Cross-platform bugs (paths, encodings, file locking) are cheap to prevent and expensive to retrofit.
**Implications.** `pathlib` everywhere; `platformdirs` for config/data/cache dirs; no shelling out; open text files with explicit `encoding="utf-8"`; be careful with file locks on Windows (close DuckDB connections, don't hold Parquet files open).

### D2 — What users install vs how we develop
**Decision.** The runtime is Python + demoparser2 + DuckDB plus a few small libraries (Typer, Rich, Pydantic, Jinja2, platformdirs, zstandard). Dev tooling (pytest, ruff, basedpyright, pre-commit, awpy) stays in dev dependency groups. **Rule:** every runtime dependency must ship prebuilt wheels for Windows and Linux on our Python versions; no Node, Docker, system services or compilers.
**Why.** Gamers must be able to install with one command. This also answers the vision's open question about dbt and Dagster.
**Revisit if** a dependency offers something we truly can't do in-house and still meets the wheel rule.

### D3 — SQL modelling: plain SQL + small runner, no dbt
**Decision.** Models are `.sql` files (one `SELECT` per file) under `src/cs_coach/models/sql/{stg,int,fct}/`. A small Python runner executes them in DuckDB in an explicit dependency order, wrapping each as `CREATE OR REPLACE TABLE|VIEW`. Data tests are SQL assertion queries that must return zero rows, run by pytest and, optionally, after each rebuild.
**Why.** dbt doesn't fit a desktop tool: heavy install, slow start-up, warehouse-oriented. It also clashes with D2. Chosen by Azulu on 2 Dec 2026 over "dbt at dev time, compiled to SQL" and "dbt in the product". Keep the runner small and well tested; a clear ADR on *why not dbt* is portfolio-worthy in its own right.
**Implications.** The model list is small (tens of models), so full rebuilds are fine; no incremental logic. Keep the dependency order declared in one place (e.g. a list in `models/registry.py`), not parsed from SQL.
**Revisit if** models exceed about 40 or the runner starts re-implementing dbt features.

### D4 — No Dagster; the CLI is the orchestrator
**Decision.** Orchestration is the CLI: `cs-coach` (no args) = ingest new demos → rebuild → print debrief. A `watch` mode may come in Phase 4.
**Why.** A per-user batch of a few demos a day needs no scheduler, and a daemon with a web UI is the wrong fit for gamers.

### D5 — Parser: demoparser2 behind an adapter
**Decision.** demoparser2 (0.42.x at time of writing; wheels for CPython 3.8–3.14 on Windows/Linux/macOS) is the only runtime parser. All parser calls live in `ingest/extract.py`, which outputs **our** schema. awpy is a dev-only dependency for cross-checking stats and, if needed, map data.
**Why.** demoparser2 exposes the player fields `rank` (m_iCompetitiveRanking), `rank_if_win/loss/tie`, `comp_wins` and `comp_rank_type`, which is where the Premier rating should be. awpy 3 now uses its own Rust parser, and its documented datasets carry no rank or mode fields. Its higher-level tables (`is_trade`, `kast`, etc.) are a useful reference, but the per-player rating is essential to the product.
**Revisit if** the Phase 0 spike shows the rating isn't in the demo (see G1), or demoparser2 stops being maintained.

### D6 — Storage: Parquet raw layer, DuckDB derived layer
**Decision.** Raw layer: one Parquet file per demo per table, at `<data_dir>/raw/<table>/match_id=<sha256>.parquet`, immutable once written. Derived layer: a single `<data_dir>/coach.duckdb` file that can always be deleted and rebuilt from the raw layer (`cs-coach rebuild`). The manifest is a table in the raw layer.
**Why.** Per-demo files make re-parsing one demo trivial and keep the raw layer append-only. A disposable derived database means schema changes never need migrations.
**Implications.** DuckDB reads raw data via `read_parquet('<data_dir>/raw/<table>/*.parquet', hive_partitioning = true)` in `stg_*` views. Hand demoparser2's DataFrames straight to DuckDB to write Parquet; don't add Polars or pandas transformations on top.

### D7 — Identity and keys
**Decision.** `match_id` = lowercase hex SHA-256 of the `.dem` file. Players are identified by `steamid` (SteamID64, `BIGINT`). Rounds by `(match_id, round_num)`, with `round_num` 1-based and excluding warm-up and knife rounds. Times are stored as `tick` (INT) plus derived seconds where useful.
**Why.** Content hashes make ingestion idempotent whatever the file names are and wherever the file sits. A `(path, size, mtime)` cache avoids re-hashing.

### D8 — Demo files: read in place, archive compressed
**Decision.** The tool reads `.dem` files where they are (auto-detected CS2 replays folder plus any configured folders) and never moves, renames or deletes them. By default it also archives each ingested demo as `<data_dir>/demos/<match_id>.dem.zst`, so data survives Valve's server expiry and CS2 clearing its replays folder, and can be re-parsed after parser fixes. Archiving can be turned off in config.
**Revisit** the friends' default in Phase 5 using the sizes and compression ratio measured in Phase 0 (G2).
**Spike 0001 (3 Dec 2026).** zstd saves only ~31% (about 140 MB per archived match). Azulu kept archiving on by default; showing archive disk usage to the user is a low-priority follow-up.

### D9 — MVP data scope
**Decision.** The MVP ingests **Premier** demos only. Other modes are recorded in the manifest as `skipped` with a reason. Leetify integration is **not built in the MVP** (config key reserved), and there is no FACEIT support.
**Why.** Azulu plays Premier with a visible rating, and Premier gives one rating axis. Own-demo priors are the default design anyway, and scope stays small until the advice is proven.

### D10 — Rating and brackets
**Decision.** Each player-match carries that player's Premier rating from the demo (exact field semantics confirmed in G1). Unrated or hidden players (rating 0 or missing) are excluded from reference distributions. The reference for a user at rating *r* is all player-matches in their own demos, weighted by a Gaussian kernel on rating difference (default bandwidth 2,000; tune in Phase 3). "Bracket above" uses the same kernel centred at *r* + 2,500 and is shown only when its effective sample is large enough. The 5k colour bands (grey <5k, light blue, blue, purple, pink, red, gold ≥30k) are for display only.
**Amended 3 Dec 2026 (spike 0001).** When the user's own rating is 0 (unrated: fewer than 10 Premier wins, or hidden), the kernel for that match is centred on the median rating of the rated players in the lobby.
**Why.** Hard bins are sparse and jumpy at their edges; a kernel degrades gracefully. Matchmaking already places the reference near the user's rating, and the kernel handles drift as the rating changes.

### D11 — Shrinkage and display thresholds
**Decision.** Empirical Bayes per metric, fitted on the kernel-weighted reference pool:
- rate metrics (successes/attempts, e.g. traded deaths / deaths): beta-binomial; posterior mean = (x + α) / (n + α + β);
- continuous per-round metrics (e.g. ADR): normal-normal; personal weight = n / (n + σ²/τ²), where τ² is the between-player variance and σ² the within-player variance.

Percentiles are shown only when the reference's Kish effective sample size is at least 50 player-matches. Results are labelled "early estimate" until the personal weight reaches 0.5.
**Why.** One mechanism handles both cold start and noise, and the "minimum sample before personal data dominates" falls out of the data per metric instead of being hand-picked. This answers the vision's §14 questions on sample size.

### D12 — Impact model
**Decision.** MVP: hand-set impact weights per metric × rating band in `content/impact.toml`, each with a one-line rationale and a source where there is one. Long-term (Phase 6): round win-probability added, with each action valued by how much it changed the round-win probability. Data-driven checks in between (e.g. which metrics differ most between adjacent bands in the reference pool) can inform the heuristic weights.

### D13 — Capture round state now
**Decision.** Every kill row carries a round-state snapshot from just before the kill: players alive per side, summed HP per side, equipment value per side, bomb planted (and site), and round time remaining.
**Why.** This keeps the win-probability model (D12) possible without re-ingesting everything, and several MVP metrics (man-advantage deaths, trades) use it anyway.

### D14 — Determinism and sessions
**Decision.** Given the same demos, code version and content version, the output is identical. A **session** is a run of matches with gaps under 4 hours. The weekly focus is computed by replaying sessions in chronological order with the sticky-focus rules, so focus history is derived data, not stored state, and survives `rebuild`. Every debrief records `code_version`, `content_version` and `schema_version`.

### D15 — Content separate from code
**Decision.** Metric registry, explanations, drills, impact weights and debrief templates live in `src/cs_coach/content/` as TOML and Jinja2 files, versioned together via `content_version`. Each metric entry has: `id`, plain-language name, beginner and advanced explanations, `direction` (higher or lower is better), `unit`, `kind` (rate or continuous), `numerator`/`denominator` definitions, sides/maps breakdown support, and linked drill ids.
**Why.** Advice quality is iterated far more often than code, and friends could contribute drills without touching Python.

### D16 — Output: structured debrief, swappable renderers
**Decision.** The coach returns a typed `Debrief` object (Pydantic, JSON-serialisable). Renderers: terminal via Rich (MVP); a static self-contained HTML file later (Phase 5), which a gamer can double-click. Evidence.dev is dropped (it needs Node). Any later interactive UI must run on the user's machine and respect D2.

### D17 — CLI, config and auto-detection
**Decision.** Typer CLI: `cs-coach` (default flow), `ingest`, `rebuild`, `debrief`, `doctor` (prints detected paths, SteamID, demo counts and problems in plain language), `config`. Config is TOML in the `platformdirs` user config dir; the env var `CS_COACH_CONFIG` overrides the location. Auto-detection:
- Steam root: Windows registry `HKCU\Software\Valve\Steam\SteamPath`; Linux `~/.local/share/Steam`, `~/.steam/steam`, Flatpak `~/.var/app/com.valvesoftware.Steam/.local/share/Steam`;
- libraries from `steamapps/libraryfolders.vdf`; replays at `<library>/steamapps/common/Counter-Strike Global Offensive/game/csgo/replays`;
- user SteamID64 from `config/loginusers.vdf` (`MostRecent` = 1), confirmed with the user on first run.

Every detected value is overridable. Error messages are written for gamers: what went wrong and what to click or type next.

### D18 — Privacy and repo hygiene
**Decision.** Never commit: `.dem` files, Parquet/DuckDB from real matches, other players' SteamIDs or names, config files, API keys, or notebook outputs. Test fixtures are tiny and anonymised (SteamIDs remapped to a fake range, names replaced) or synthetic. Exploration code goes in `spikes/` as plain `.py` scripts; anything with real data goes in git-ignored `scratch/`. Findings are written up by hand in `docs/spikes/`.
**Why.** Public real-name repo, and demos contain nine other people's identities.

### D19 — Licence
**Decision.** MIT. Chosen by Azulu on 2 Dec 2026. It matches demoparser2, awpy, DuckDB and Polars, and AGPL's extra protection matters little for a local tool. He can relicense while he is the sole author.

### D20 — Python and tooling
**Decision.** `uv` for env, lockfile and packaging; `src/` layout; package `cs_coach`, distribution and command `cs-coach` (working name; see open questions). `requires-python = ">=3.12"`, development on 3.13, CI on 3.12 and 3.13 × Ubuntu and Windows. ruff (lint + format), basedpyright (pyright-compatible and pip-installable without system Node; strict on `coach/` and `models/`), pytest, pre-commit. GitHub Actions CI. Conventional, small commits.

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

Do these on 5–10 of Azulu's own Premier demos, as scripts in `spikes/`, with results written to `docs/spikes/0001-feasibility.md`. Each gate needs an explicit pass/fail.

- **G1 — Rating in the demo.** For Premier demos, does `rank` hold each player's CS Rating for all 10 players? What value does `comp_rank_type` take for Premier vs other modes? What do unrated or hidden players show? Does it reflect the pre-match rating? Compare against the in-game scoreboard. *If it fails:* stop and report; the fallback is the user's own rating from config plus Leetify enrichment moving into the MVP, and that needs a decision from Azulu.
- **G2 — Sizes and speed.** Demo size on disk, parse time and peak memory per demo on Azulu's machine, Parquet size per demo, `.dem.zst` compression ratio. Feeds D8.
- **G3 — Metric feasibility.** For each Tier A/B metric: computable? Edge cases (warm-up, overtime, disconnects, team switch at half-time, bots)? ADR and KAST within a small tolerance of CS Demo Manager and/or Leetify for the same matches?
- **G4 — One real question.** "When do I die untraded?", answered for Azulu across the sample, as a first taste of the coach.

Also record the raw schema the spike ended up needing; it becomes the Phase 1 data contract.

## First Claude Code session: suggested order

1. Read the three docs. Ask Azulu for anything missing (e.g. the GitHub repo name, if he wants something other than `cs-coach`).
2. Scaffold: `git init`; `uv init --package` with `src/` layout; `pyproject.toml` with dependency groups; MIT `LICENSE` (Azulu's name); `.gitignore` covering D18 (`*.dem`, `*.dem.zst`, `*.parquet`, `*.duckdb`, `scratch/`, `.env`, `config.toml` outside `docs/`); pre-commit (ruff, basedpyright, end-of-file and whitespace fixers, a check blocking files over 1 MB); GitHub Actions CI (lint, type-check, test; Ubuntu + Windows × 3.12/3.13); a minimal README (what it is, status: pre-alpha).
3. Split D1–D20 into ADRs in `docs/adr/` (short format: context, decision, consequences, revisit-if), plus `0000-record-architecture-decisions.md`. Then replace the decision log here with a pointer to the ADRs.
4. Start Phase 0. Azulu downloads 5–10 recent Premier demos in CS2 (Watch → Your Matches → Download) and confirms where they landed.
5. Don't push to GitHub or create the remote without Azulu's go-ahead.

## Still open (not blocking Phase 0–3)

- Automatic demo download that friends can set up (share codes + game authentication code; cs-demo-downloader-style approaches need a secondary Steam account). Phase 4.
- Windows install path for friends: one-line `uv`-based installer vs packaged executable (PyInstaller/Nuitka). Phase 5. The D2 wheel rule keeps both options open.
- Public name: is "CS2" in the name acceptable under Valve's trademark guidelines before public release? "Leetify" must not be in the name.
- Show archive disk usage to the user (always, or only when free space is low or the archive is large). Low priority; from spike 0001.
- Tuning: kernel bandwidth, "bracket above" offset, display thresholds, session gap, focus-switch rules. Tune on real data in Phase 3.
