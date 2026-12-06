# 0002. Small runtime with prebuilt wheels only

- Status: Amended (2026-12-03: tiered dependency rule; 2026-12-06: the local web app)
- Handover ref: D2
- Date: 2026-12-02

## Context

Gamers must be able to install with one command, without compilers, Node, Docker or background services. The vision asked whether dbt or Dagster belong in the product.

## Decision

The runtime is Python + demoparser2 + DuckDB plus a few small libraries (Typer, Rich, Pydantic, Jinja2, platformdirs, zstandard). Dev tooling (pytest, ruff, basedpyright, pre-commit, awpy) stays in dev dependency groups. Every runtime dependency must ship prebuilt wheels for Windows and Linux on our Python versions. Adding a runtime dependency needs the author's go-ahead (relaxed by the amendment below).

## Consequences

- Rules out dbt and Dagster in the product (see 0003, 0004).
- Spike 0001: demoparser2 itself pulls in numpy, pandas, polars and pyarrow (~300 MB installed). All have wheels, so the rule holds, but install size matters for the Phase 5 install path.
- Which dependencies need asking about: see the amendment.

## Revisit if

A dependency offers something we truly can't do in-house and still meets the wheel rule.

## Amendment (2026-12-03, tiered dependency rule)

Asking before every runtime dependency was stricter than the goal needs. The goal is a one-command install with no compilers or services; that is what the wheel rule protects. Install size is dominated by demoparser2's own dependencies (pyarrow ~165 MB, pandas ~53 MB, numpy ~33 MB), so a small library makes no measurable difference. The blanket rule also led ADR 0026 to drop Jinja2, which this ADR had already approved.

Runtime dependencies now fall into three tiers:

1. **Hard rules (no exceptions without a new ADR).** Prebuilt wheels for Windows and Linux on every supported Python version (3.12, 3.13). No services, Node, Docker or build-time compilers. Nothing that makes network calls or adds randomness to metrics or focus selection (ADR 0014). Only `ingest/extract.py` imports demoparser2 (ADR 0005).
2. **Pre-approved.** demoparser2, DuckDB, Typer, Rich, Pydantic, Jinja2, platformdirs, zstandard.
3. **Add, then record it in the commit message.** A small, widely used, actively maintained library under an MIT-compatible licence, pure Python or shipping wheels as above, that adds no more than ~10 MB installed including its own dependencies.

Ask the author first for anything else: heavier libraries, native code without full wheel coverage, many transitive dependencies, a library that overlaps a core piece (parser, DuckDB, Rich, Pydantic), or one whose licence or maintenance is unclear.

Dev dependencies (dependency groups) are not covered by this ADR; add them as needed.

## Amendment (2026-12-06, the local web app)

The GUI is a web app that cs-coach serves on `127.0.0.1` while the player has it open (ADR 0032). That is not a background service in this ADR's sense: nothing runs unless the player started it, and it stops when they close it. It uses only the standard library and Jinja2, so the dependency tiers are unchanged.
