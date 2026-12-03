# 0002. Small runtime with prebuilt wheels only

- Status: Accepted
- Handover ref: D2
- Date: 2026-12-02

## Context

Gamers must be able to install with one command, without compilers, Node, Docker or background services. The vision asked whether dbt or Dagster belong in the product.

## Decision

The runtime is Python + demoparser2 + DuckDB plus a few small libraries (Typer, Rich, Pydantic, Jinja2, platformdirs, zstandard). Dev tooling (pytest, ruff, basedpyright, pre-commit, awpy) stays in dev dependency groups. Every runtime dependency must ship prebuilt wheels for Windows and Linux on our Python versions. Adding a runtime dependency needs the author's go-ahead.

## Consequences

- Rules out dbt and Dagster in the product (see 0003, 0004).
- Spike 0001: demoparser2 itself pulls in numpy, pandas, polars and pyarrow (~300 MB installed). All have wheels, so the rule holds, but install size matters for the Phase 5 install path.

## Revisit if

A dependency offers something we truly can't do in-house and still meets the wheel rule.
