# 0022. Raw layer contract

- Status: Accepted
- Date: 2026-12-03

## Context

Phase 1 fixes the shape of the raw layer, which is written once per demo and read by every later phase. The Phase 0 spike drafted the tables (spike 0001). Two things came up while building ingestion:

- pandas turns integer columns into floats when a value is missing (e.g. a disconnected player at a snapshot tick), so the same column had different types in different demos. Going through floats would also corrupt 17-digit SteamIDs.
- The spike's single-pass design (one `parse_events` and one `parse_ticks` call per demo) means the adapter has to split those results into tables.

## Decision

- The raw layer stays close to demoparser2's output: parser column names, no renaming beyond the `match_id` column, no business logic. Naming conventions and cleaning live in `stg_*`.
- The adapter (`ingest/extract.py`) may do only this shaping: split the batched parser results into tables, drop event player properties a table doesn't need, join `player_matches` to `rank_update`, and pin column types (ticks, counts, ratings and team numbers to nullable `BIGINT`; SteamIDs to `BIGINT`, converted value by value). This amends ADR 0006's "no pandas transformations".
- The user's identity is not in the raw layer (`is_user` is derived in `stg_*` from the configured or detected SteamID), so changing the SteamID never needs a re-ingest.
- Rounds are stored as `round_events` and assembled into one row per round in SQL.
- The manifest is a single Parquet file in `raw/manifest/`, rewritten atomically after each demo. A file is re-read when its size or mtime changes, or when `SCHEMA_VERSION` changes; failed demos are retried only when the parser or app version changes.
- The archive keeps the `.dem.info` sidecar next to the `.dem.zst`, because the match time comes from it.
- Tables and columns are listed in `CLAUDE.md` (Data contract). `SCHEMA_VERSION` in `ingest/raw.py` is bumped whenever a raw table changes shape.

## Consequences

- Every raw table has one schema across all 8 spike demos; two ingestion runs produce byte-identical Parquet (D14).
- Ingesting 8 demos takes about 40 s on the author's machine (hash, parse and archive; about 3.5 s of that per demo is parsing), with peak memory around 0.8 GB.
- `stg_*` models must handle the parser's column names and the three weapon-name schemes noted in spike 0001.

## Revisit if

A demoparser2 upgrade renames columns (bump `SCHEMA_VERSION` and re-ingest from the archive), or Phase 3 needs full-resolution positions before deaths.
