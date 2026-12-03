# 0003. SQL models as plain files with a small runner, not dbt

- Status: Accepted
- Handover ref: D3
- Date: 2026-12-02

## Context

The modelling layer is a natural fit for SQL, and the author wants to learn dbt. But dbt is heavy to install, slow to start and warehouse-oriented, and conflicts with 0002. Options weighed: dbt in the product; dbt at dev time compiled to SQL; plain SQL with a small runner.

## Decision

Models are `.sql` files (one `SELECT` per file) under `src/cs_coach/models/sql/{stg,int,fct}/`. A small Python runner executes them in DuckDB in an explicit dependency order declared in one place (`models/registry.py`), wrapping each as `CREATE OR REPLACE TABLE|VIEW`. Data tests are SQL queries that must return zero rows, run by pytest and optionally after each rebuild. Chosen by the author on 2 Dec 2026.

## Consequences

- Tens of models; full rebuilds are fine, no incremental logic.
- The runner must stay small and well tested.
- A clear "why not dbt" record is useful in its own right.

## Revisit if

Models exceed about 40 or the runner starts re-implementing dbt features.
