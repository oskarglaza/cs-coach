# 0004. No orchestrator: the CLI runs the pipeline

- Status: Accepted
- Handover ref: D4
- Date: 2026-12-02

## Context

A user produces a few demos a day. A scheduler or daemon with a web UI is the wrong shape for gamers.

## Decision

Orchestration is the CLI: `cs-coach` with no arguments ingests new demos, rebuilds and prints the debrief. A `watch` mode may come in Phase 4.

## Consequences

- No Dagster or other orchestrator dependency.
- Each step (`ingest`, `rebuild`, `debrief`) is also a subcommand.

## Revisit if

Users need background processing that a simple watch mode can't provide.
