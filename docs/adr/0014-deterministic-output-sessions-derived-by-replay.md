# 0014. Deterministic output; sessions derived by replay

- Status: Amended (2026-12-06: no sessions; replay per match)
- Handover ref: D14
- Date: 2026-12-02

## Context

Trust comes from consistency: the same data must give the same advice. Focus history must survive `rebuild`.

## Decision

Given the same demos, code version and content version, output is identical: no unseeded randomness, no LLM calls, no wall-clock dependence. A session is a run of matches with gaps under 4 hours. The weekly focus is computed by replaying sessions in chronological order with the sticky-focus rules, so focus history is derived data, not stored state. Every debrief records `code_version`, `content_version` and `schema_version`.

## Consequences

- Spike 0001: the match timestamp comes from the `.dem.info` sidecar (`matchtime`); file mtimes are download times. Fall back to mtime, flagged, when there is no `.info` file.
- `uv.lock` is committed so installs are reproducible.

## Revisit if

Never for determinism; the session gap is tuned in Phase 3.

## Amendment (2026-12-06, no sessions)

Sessions are removed (ADR 0033). The focus history is replayed match by match, in order; everything else here stands.
