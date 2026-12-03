# 0006. Storage: immutable Parquet raw layer, disposable DuckDB derived layer

- Status: Accepted
- Handover ref: D6
- Date: 2026-12-02

## Context

Re-parsing one demo must be easy, the raw layer should be append-only, and schema changes shouldn't need migrations.

## Decision

Raw layer: one Parquet file per demo per table at `<data_dir>/raw/<table>/match_id=<sha256>.parquet`, immutable once written; the manifest is a raw-layer table. Derived layer: one `<data_dir>/coach.duckdb`, always deletable and rebuilt by `cs-coach rebuild`. `stg_*` views read the raw files with `read_parquet(..., hive_partitioning = true)`. Parser DataFrames go straight to DuckDB to write Parquet, without Polars or pandas transformations on top.

## Consequences

- Schema changes to derived tables are a rebuild, not a migration.
- Spike 0001: about 0.9 MB of Parquet per match, 81% of it 4 Hz positions.

## Revisit if

The raw layer grows enough that per-demo files become a performance problem.

## Amendment (2026-12-03, Phase 1)

The parser adapter may split, join and type-pin parser output before writing (see ADR 0022). The manifest is one Parquet file at `raw/manifest/manifest.parquet`.
