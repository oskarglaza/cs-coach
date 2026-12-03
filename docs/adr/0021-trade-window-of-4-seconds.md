# 0021. Trade window of 4 seconds

- Status: Accepted
- Date: 2026-12-03

## Context

Traded deaths, trade kills and KAST all depend on a trade window. The handover assumed 5 s. Users will compare our numbers with Leetify's, so they should agree where definitions overlap.

## Decision

A death is traded if the killer is killed by the victim's team within **4 seconds** (converted to ticks with the demo's tickrate). Confirmed by the author on 3 Dec 2026.

## Consequences

- Spike 0001: with 4 s, KAST matches Leetify on all 7 checked matches; 3–3.5 s and 5 s each break one match. Leetify's window lies between 4.0 and 4.4 s.
- The window is a single constant used by every trade-based metric.

## Revisit if

Leetify changes its definition, or Phase 3 shows a different window gives better advice.
