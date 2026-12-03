# CLAUDE.md — CS2 Coach

Local-first, open-source CS2 coach: parses a player's own demos, compares them with the other players in their lobbies at the same Premier rating, and pushes one prioritised, actionable focus at a time.

**Start here:** `docs/handover.md` (context, Phase 0 gates, open questions) → `docs/product-vision.md` (what and why) → `docs/adr/` (the source of truth for decisions; D1–D20 = ADR 0001–0020).

## People and platforms

- Author: Azulu, a data engineer (strong Python and SQL) and newer CS2 player. Develops on **Fedora Linux**; plays CS2 natively there, in **Premier**.
- End users: **gamers, not engineers**, mostly on **Windows**. Every user-facing message, error and install step must make sense to someone who has never opened a terminal on purpose.
- British English in docs, user-facing text and comments.

## Hard rules

1. **Runtime stays small (D2).** Runtime dependencies must ship prebuilt wheels for Windows and Linux. No dbt, Dagster, Node, Docker or services. Ask before adding any runtime dependency.
2. **Cross-platform (D1).** `pathlib`, `platformdirs`, explicit `encoding="utf-8"`, no shelling out, close DuckDB connections promptly. CI runs on Ubuntu and Windows.
3. **Deterministic (D14).** No randomness without a fixed seed, no LLM calls, no wall-clock dependence in metrics or focus selection. Same demos + code version + content version → same output.
4. **Privacy (D18).** Never commit `.dem`/`.dem.zst`, real-match Parquet or DuckDB files, other players' SteamIDs or names, configs or keys. Fixtures must be tiny and anonymised or synthetic. Real-data exploration goes in git-ignored `scratch/`.
5. **Never touch the user's demo files** (D8): read only; no moving, renaming or deleting.
6. **Parser isolation (D5):** only `ingest/extract.py` imports `demoparser2`.
7. Don't push, create remotes or publish packages without Azulu's go-ahead.

## Layout (target)

```
src/cs_coach/
  cli.py              # Typer entry point: cs-coach, ingest, rebuild, debrief, doctor, config
  config.py           # TOML config (platformdirs), Pydantic models
  steam.py            # Steam root / libraries / replays folder / SteamID64 auto-detection
  ingest/             # discover → hash → extract (demoparser2) → write Parquet → manifest
  models/             # SQL model runner + registry (explicit dependency order)
    sql/stg/ int/ fct/
  coach/              # reference distributions, shrinkage, priority, focus, Debrief object
  render/             # terminal (Rich); later static HTML
  content/            # metrics.toml, drills.toml, impact.toml, templates/*.j2
tests/                # pytest; fixtures/ = tiny anonymised Parquet
spikes/               # throwaway exploration scripts (no outputs committed)
docs/                 # vision, handover, adr/, spikes/
```

## Commands (once scaffolded)

```bash
uv sync                              # install runtime + dev deps
uv run cs-coach doctor               # show detected paths/SteamID/problems
uv run cs-coach                      # ingest new demos → rebuild → debrief
uv run pytest                        # tests
uv run ruff check . && uv run ruff format --check .
uv run basedpyright
```

## Data contract

**Storage (D6).** Raw: `<data_dir>/raw/<table>/match_id=<sha256>.parquet`, one file per demo per table, immutable. Derived: `<data_dir>/coach.duckdb`, disposable, rebuilt from the raw layer by `cs-coach rebuild`. Archive: `<data_dir>/demos/<match_id>.dem.zst`.

**Keys (D7).** `match_id` = hex SHA-256 of the `.dem`; `steamid` = SteamID64 as `BIGINT`; rounds keyed by `(match_id, round_num)`, 1-based, excluding warm-up and knife rounds; time as `tick` (INT), seconds derived.

**Naming.** snake_case everywhere. `side` ∈ {`'CT'`, `'T'`}. Booleans prefixed `is_`/`has_`. Counts `n_*`. Rates are 0–1 floats named `*_rate`. Ticks `*_tick`, seconds `*_s`.

**Raw tables (grain).** Finalise after Phase 0:
- `manifest`: one row per demo file seen (`match_id`, `path`, `size_bytes`, `mtime`, `status` ∈ {ingested, skipped, failed}, `reason`, `parser`, `parser_version`, `schema_version`, `ingested_at`)
- `matches`: one per match (map, mode / `comp_rank_type`, tickrate, final score, n_rounds, demo timestamp)
- `player_matches`: one per player per match (`steamid`, name, starting side, `rating` (Premier), `rating_type`, `is_user`)
- `rounds`: one per round (start/freeze-end/end ticks, winner side, reason, equipment value per side)
- `kills`: one per kill, **including a round-state snapshot** (alive per side, HP per side, equipment value per side, bomb planted/site, time remaining; D13)
- `damages`, `shots` (with shooter velocity), `grenades` (throw + detonate), `blinds`, `purchases`, `bomb_events`: one per event
- `death_inventory`: one per death (utility held at the death tick)
- `positions`: sampled player positions (a few Hz), plus full resolution in short windows before deaths

**Models (D3).** `stg_*` = typed views over raw Parquet; `int_*` = reusable logic (trades, opening duels, round state); `fct_player_round`, `fct_player_match` (one row per player per match per metric family). One `SELECT` per `.sql` file; the runner wraps it. Dependency order is declared in `models/registry.py`. Data tests are `tests/sql/*.sql` queries that must return zero rows.

## Coaching logic (summary)

- Reference pool: all player-matches in the user's own Premier demos, Gaussian-weighted by rating distance (D10). Unrated players excluded; when the user is unrated, centre on the lobby's median rating.
- Shrinkage: beta-binomial for rates, normal-normal for continuous metrics (D11). Show percentiles only when the effective reference sample is ≥ 50; label "early estimate" until personal weight ≥ 0.5.
- priority = gap × impact; impact from `content/impact.toml` per rating band (D12).
- One sticky weekly focus, derived by replaying sessions (gap > 4 h = new session) in order (D14).
- Every debrief item: cause → drill → evidence rounds/ticks → success criterion.

## Working style

- Small, reviewable commits; conventional-commit messages.
- Tests first for metric logic: build a fixture that reproduces the situation (e.g. a trade within 4 s) and assert the metric.
- When a change affects a decision, update or add an ADR in the same change.
- When unsure about a product or design choice, ask Azulu rather than guessing; for routine engineering choices, decide and note it in the PR or commit.
