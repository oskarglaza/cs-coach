# CLAUDE.md — CS2 Coach

Local-first, open-source CS2 coach: parses a player's own demos, compares them with the other players in their lobbies at the same Premier rating, and pushes one prioritised, actionable focus at a time.

**Start here:** `docs/handover.md` (context, Phase 0 gates, open questions) → `docs/product-vision.md` (what and why) → `docs/roadmap.md` (tasks; status on GitHub, see "Tracking") → `docs/adr/` (the source of truth for decisions; D1–D20 = ADR 0001–0020).

## People and platforms

- Author: a data engineer (strong Python and SQL) and newer CS2 player. Develops on **Fedora Linux**; plays CS2 natively there, in **Premier**.
- End users (from Phase 5): **gamers, not engineers**, mostly on **Windows**. Until then the only user is the author, on Linux. Every user-facing message, error and install step must make sense to someone who has never opened a terminal on purpose.
- British English in docs, user-facing text and comments.

## Hard rules

1. **Runtime stays small (D2, ADR 0002 amendment).** Runtime dependencies must ship prebuilt wheels for Windows and Linux. No dbt, Dagster, Node, Docker, services or network calls. Pre-approved: demoparser2, DuckDB, Typer, Rich, Pydantic, Jinja2, platformdirs, zstandard. A small, well-maintained, MIT-compatible library (≤ ~10 MB with its dependencies) may be added with a note in the commit message; ask before anything heavier, native without full wheel coverage, or overlapping a core piece.
2. **Cross-platform (D1).** `pathlib`, `platformdirs`, explicit `encoding="utf-8"`, no shelling out, close DuckDB connections promptly. CI runs on Ubuntu only: Windows is out of the MVP and returns in Phase 5 (ADR 0001 amendment), so keep these habits but don't spend effort on Windows-specific work before then.
3. **Deterministic (D14).** No randomness without a fixed seed, no LLM calls, no wall-clock dependence in metrics or focus selection. Same demos + code version + content version → same output.
4. **Privacy (D18).** Never commit `.dem`/`.dem.zst`, real-match Parquet or DuckDB files, other players' SteamIDs or names, configs or keys. Fixtures must be tiny and anonymised or synthetic. Real-data exploration goes in git-ignored `scratch/`.
5. **Never touch the user's demo files** (D8): read only; no moving, renaming or deleting.
6. **Parser isolation (D5):** only `ingest/extract.py` imports `demoparser2`.
7. Don't push, create remotes or publish packages without the author's go-ahead.
8. **Identity separation.** The local system or Claude account username (the one in the home directory path) belongs to a separate identity. Never write it in anything public: commits, branch names, issues, PRs, comments, the GitHub project, docs or code. Refer to the author as "the author"; on GitHub the only identity is the repo owner's account.

## Layout (target)

```
src/cs_coach/
  cli.py              # Typer entry point: cs-coach, ingest, rebuild, profile, debrief, watch, doctor, config
  watch.py            # when watch mode reads demos and shows the session debrief (ADR 0004)
  config.py           # TOML config (platformdirs), Pydantic models
  steam.py            # Steam root / libraries / replays folder / SteamID64 auto-detection
  ingest/             # discover → hash → extract (demoparser2) → write Parquet → manifest
  models/             # SQL model runner + registry (explicit dependency order)
    sql/stg/ int/ fct/
  coach/              # reference distributions, shrinkage, priority, focus, Profile object
  render/             # terminal (Rich); later static HTML
  content/            # metrics.toml, drills.toml, tips.toml, impact.toml (text is assembled in render/, ADR 0026)
tests/                # pytest; fixtures/ = tiny anonymised Parquet
spikes/               # throwaway exploration scripts (no outputs committed)
docs/                 # vision, handover, roadmap, adr/, spikes/
```

## Commands (once scaffolded)

```bash
uv sync                              # install runtime + dev deps
uv run cs-coach doctor               # show detected paths/SteamID/problems
uv run cs-coach                      # ingest new demos → rebuild → player profile
uv run cs-coach debrief              # the latest session only
uv run cs-coach rebuild              # rebuild coach.duckdb from the raw layer
uv run pytest                        # tests
# Real-data checks (the author's machine only): CS_COACH_TEST_DATA_DIR=<data dir>
# CS_COACH_TEST_STEAMID=<SteamID64> CS_COACH_TEST_DEMO=<one .dem> uv run pytest
# With bin/csda (CS Demo Manager's analyser, git-ignored) present, this also checks every
# player against csda (ADR 0024); CS_COACH_CSDA=<path> points elsewhere.
uv run ruff check . && uv run ruff format --check .
uv run basedpyright
```

## Data contract

**Storage (D6, ADR 0022).** Raw: `<data_dir>/raw/<table>/match_id=<sha256>.parquet`, one file per demo per table, written once. Manifest: `<data_dir>/raw/manifest/manifest.parquet` (one file, rewritten atomically after each demo). Derived: `<data_dir>/coach.duckdb`, disposable, rebuilt from the raw layer by `cs-coach rebuild`. Archive: `<archive_dir>/<match_id>.dem.zst` plus `<match_id>.dem.info`; `archive_dir` defaults to `<data_dir>/demos` and can be set separately (ADR 0008 amendment).

**Keys (D7).** `match_id` = hex SHA-256 of the `.dem`; `steamid` = SteamID64 as `BIGINT`; rounds keyed by `(match_id, round_num)`, 1-based, excluding warm-up and knife rounds; time as `tick` (INT), seconds derived.

**Naming.** snake_case everywhere. `side` ∈ {`'CT'`, `'T'`}. Booleans prefixed `is_`/`has_`. Counts `n_*`. Rates are 0–1 floats named `*_rate`. Ticks `*_tick`, seconds `*_s`.

**Raw tables (schema version 1, ADR 0022).** Close to demoparser2's output: parser column names, every row carries `match_id` first, ticks/counts/ratings/team numbers pinned to `BIGINT` and SteamIDs to `BIGINT`. Renaming to the conventions above (`rating`, `side`, `round_num`, …) and all cleaning happens in `stg_*`. Only Premier (`comp_rank_type = 11`) and Competitive (`12`) demos get raw files (ADR 0029, codes in `ingest/modes.py`); others, such as Wingman (`7`), are `skipped` in the manifest. `stg_matches.mode` ∈ {`'premier'`, `'competitive'`}; in Competitive `rank` is the map's skill group, so it goes in `skill_group` and `rating` stays NULL. Bump `SCHEMA_VERSION` in `ingest/raw.py` whenever a raw table changes shape.
- `manifest`: one row per demo file seen (`path`, `size_bytes`, `mtime_ns`, `match_id`, `status` ∈ {ingested, skipped, failed}, `reason`, `parser`, `parser_version`, `schema_version`, `app_version`, `has_info_file`, `rank_type`, `is_archived`, `ingested_at`)
- `matches`: one per match (`map_name`, `server_name`, `patch_version`, `match_time` + `match_time_source` ∈ {info_file, file_mtime}, `tickrate`, `n_players`)
- `player_matches`: one per player per match, at the first freeze end (`steamid`, `name`, `team_num`, `rank` = pre-match CS Rating, 0 = unrated, `comp_rank_type`, `comp_wins`, `rank_if_*`) joined to the match-end `rank_update` (`rank_old`, `rank_new`, `rank_change`, `rank_type_id`, `num_wins`). No `is_user`: the user is a setting, so it's derived in `stg_*`.
- `round_events`: one per `begin_new_match` / `round_start` / `round_freeze_end` / `buytime_ended` / `round_end` (`event`, `tick`, `round`, `winner`, `reason`); `stg_rounds` assembles one row per round
- `kills` (`player_death`), `damages` (`player_hurt`, uncapped `dmg_health`), `shots` (`weapon_fire` + shooter velocity, pitch/yaw, scoped, weapon), `blinds` (`player_blind`), `grenades` (5 detonate events, `event`), `bomb_events` (7 events, `event`), `disconnects`: one per event, with `user_`/`attacker_`/`assister_` prefixed XYZ and `team_num`, plus `total_rounds_played`, `is_warmup_period`, `is_bomb_planted`, `game_time`, `round_start_time`
- `kill_state`: one per player per kill, at kill tick − 1 (`team_num`, `is_alive`, `health`, `armor_value`, `has_helmet`, `has_defuser`, `current_equip_value`, `inventory`); round state (D13) and inventory at death both derive from it
- `player_round_economy`: one per player per round per `snapshot` ∈ {freeze_end, buytime_end} (`balance`, `cash_spent_this_round`, `current_equip_value`, `round_start_equip_value`, `inventory`); GOTV demos have no purchase event
- `positions`: one per player per tick at 4 Hz (every 16 ticks) from match start to the last round end (`X`, `Y`, `Z`, `yaw`, `pitch`, `health`, `is_alive`, `team_num`). Full-resolution windows before deaths are deferred (schema version 2 if needed).

**Models (D3).** `stg_*` = typed views over raw Parquet; `int_*` = reusable logic (trades, opening duels, round state); `fct_player_round` (one row per player per round played), `fct_player_match` (one row per player per match, every `n_*` count next to the rate built from it). One `SELECT` per `.sql` file; the runner wraps it. Dependency order is declared in `models/registry.py`; metric parameters live in `models/params.py` and reach SQL via `coach_settings`. Data tests are `tests/sql/*.sql` queries that must return zero rows. Conventions: ADR 0023. Metric tests build the situation with `tests/synth.py`.

## Coaching logic (summary)

- Reference pool: all player-matches in the user's own Premier demos, Gaussian-weighted by rating distance (D10). Unrated players excluded; when the user is unrated, centre on the lobby's median rating. The user's Competitive matches count for the user's own data but give no reference rows and no centre (ADR 0029).
- Shrinkage: beta-binomial for rates, normal-normal for continuous metrics (D11). Show percentiles only when the effective reference sample is ≥ 50; label "early estimate" until personal weight ≥ 0.5.
- priority = gap × impact; impact from `content/impact.toml` per rating band (D12).
- One sticky weekly focus, derived by replaying sessions (gap > 4 h = new session) in order (D14).
- The player profile is the home view: plan (focus + up next), strengths, trends, focus history; the session debrief is a second view (ADR 0031).
- Every focus item: cause → drill → evidence rounds/ticks → success criterion.

## Working style

- Small, reviewable commits; conventional-commit messages.
- Tests first for metric logic: build a fixture that reproduces the situation (e.g. a trade within 4 s) and assert the metric.
- When a change affects a decision, update or add an ADR in the same change.
- When unsure about a product or design choice, ask the author rather than guessing; for routine engineering choices, decide and note it in the PR or commit.

## Tracking

`docs/roadmap.md` holds each task's text and acceptance check; GitHub holds the status. Phases are milestones, each task is an issue titled `N.M Title` in `oskarglaza/cs-coach`, and the [CS2 Coach project](https://github.com/users/oskarglaza/projects/2) shows progress. The repo is public: issues follow rule 4 (no other players' names or SteamIDs, no match data).

- What's next: `gh issue list --state open --milestone "<phase>"`; an issue's blockers: `gh api repos/oskarglaza/cs-coach/issues/<N>/dependencies/blocked_by --jq '.[].number'`.
- Finishing a task: put `Closes #N` in the commit message; pushing to `main` closes the issue.
- A new task gets a roadmap entry, an issue and an `Issue: [#N]` line (reference defined at the bottom of `roadmap.md`) in the same change, plus labels from: ingest, models, coach, content, render, cli, build, docs.
- A task that can't start or finish until another is done gets a blocked-by link: `gh api -X POST repos/oskarglaza/cs-coach/issues/<N>/dependencies/blocked_by -F issue_id=<blocker's REST id>`.
- Changing an acceptance check: update the issue body too. Don't rename a roadmap heading that an issue links to.
