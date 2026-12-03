# 0023. Model conventions

- Status: Accepted
- Date: 2026-12-03

## Context

Phase 2 turns ADR 0003's "plain SQL files and a small runner" into code. A few choices shape every model and the coaching logic built on them, so they are recorded here rather than left to be read out of the SQL.

## Decision

- **Build.** `cs-coach rebuild` builds every model into `coach.duckdb.building` and renames it over `coach.duckdb` only when all models succeed, so a failed rebuild keeps the previous database. Plain `cs-coach` reads new demos, then rebuilds. A rebuild takes under a second for 8 matches.
- **Sources.** The runner creates one `raw_<table>` view per raw table over its Parquet files, and the macros in `models/sql/macros.sql` (`side_of`, `weapon_id`, `is_player`, `ticks_to_s`). Models read only `raw_*`, `coach_settings` and models built before them; a test checks this against the registry.
- **Parameters.** Numbers that define metrics (trade window, moving-shot speed, minimum flash duration) live in `models/params.py` and reach SQL through the one-row `coach_settings` table, together with the user's SteamID. Changing the SteamID never needs a re-ingest (ADR 0022).
- **Materialisation.** `stg_*` are views, except those read many times or joined expensively (`stg_rounds`, `stg_kills`, `stg_damages`, `stg_player_rounds`), which are tables. `int_*` and `fct_*` are tables.
- **Facts keep counts next to rates.** `fct_player_round` has one row per player per round played, with counts and flags. `fct_player_match` has one row per player per match with every numerator and denominator (`n_*`) beside the rate or per-round value built from them, because shrinkage (ADR 0011) needs both. A rate is NULL when its denominator is 0.
- **Rounds played** come from live position samples, not the match total, so disconnects are handled.
- **Trade opportunities** (the trade-kill rate's denominator) are teammate deaths to an enemy, in the round, while the player was still alive. Distance to the teammate isn't used yet; spike 0001 suggested it, and Phase 3 can add it if the metric is noisy.
- **Tests.** Metric logic is tested on synthetic matches (`tests/synth.py`), written as raw Parquet with the real schema (`tests/fixtures/raw_schema.json`). Data tests (`tests/sql/*.sql`, zero rows = pass) run on a synthetic match in CI, and on real data when `CS_COACH_TEST_DATA_DIR` is set. `tests/test_validation_real.py` checks the user's numbers against spike 0001's Leetify-validated table when `CS_COACH_TEST_STEAMID` is also set.

## Consequences

- The user's K, D, A, ADR and KAST on the 8 spike matches reproduce spike 0001's validated table exactly.
- The schema snapshot must be refreshed when `SCHEMA_VERSION` changes, or the synthetic matches drift from real ones.
- 18 models so far; ADR 0003's revisit point is about 40.

## Revisit if

Rebuilds get slow enough to want incremental builds, or Phase 3 needs per-round facts the current grain can't give.
