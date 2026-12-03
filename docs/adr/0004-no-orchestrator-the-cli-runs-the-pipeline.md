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

## Amendment (2026-12-03, watch mode)

`cs-coach watch` (roadmap 4.1) is a foreground loop in the same process, not a daemon or service:

- It first does what plain `cs-coach` does, then looks at the demo folders every 5 seconds by listing them. Polling, not file-system events: no new dependency, and it works the same on Linux and Windows.
- A new or changed demo is read once its size and modification time have stayed the same for 10 seconds, so a demo still downloading isn't read half-written. If one is read early anyway, it fails, and it's read again when the file changes.
- The debrief shows once new demos have been read and nothing else has turned up for 60 seconds. Downloading several matches in a row gives one debrief, not one per match. This is the "session end" for watch mode. It's unrelated to the 4-hour session gap (ADR 0014), which still decides what the debrief says.
- The timings live in `watch.py`. They decide when the pipeline runs, never what it outputs (ADR 0014).
- Ctrl+C stops it. Each demo's raw files and manifest row are written atomically, so stopping mid-read loses nothing.
