# 0020. Python and tooling

- Status: Accepted
- Handover ref: D20
- Date: 2026-12-02

## Context

A portfolio-quality, reproducible setup that installs cleanly on Windows and Linux.

## Decision

`uv` for env, lockfile and packaging; `src/` layout; package `cs_coach`, distribution and command `cs-coach` (working name). `requires-python = ">=3.12"`, development on 3.13, CI on 3.12 and 3.13 × Ubuntu (Windows from Phase 5, see the ADR 0001 amendment). ruff (lint + format), basedpyright (standard mode, strict on `coach/` and `models/`), pytest, pre-commit, GitHub Actions CI. Conventional, small commits.

## Consequences

- `uv.lock` and `.python-version` are committed (re-included in `.gitignore` because global gitignores often exclude them).

## Revisit if

Uv or basedpyright stop being maintained.
