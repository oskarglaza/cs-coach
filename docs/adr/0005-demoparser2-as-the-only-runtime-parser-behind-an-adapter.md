# 0005. demoparser2 as the only runtime parser, behind an adapter

- Status: Accepted
- Handover ref: D5
- Date: 2026-12-02

## Context

The product depends on each player's Premier rating. demoparser2 exposes `rank`, `rank_if_*`, `comp_wins` and `comp_rank_type`. awpy 3 uses its own parser and its datasets carry no rank or mode fields, though its higher-level tables are a useful reference.

## Decision

demoparser2 is the only runtime parser. All parser calls live in `ingest/extract.py`, which outputs our own schema. awpy is a dev-only dependency for cross-checks.

## Consequences

- Swapping parsers touches one module.
- Spike 0001 confirmed the rating fields (G1). Each `parse_event` call is a full pass over the file, so `extract.py` should make one batched `parse_events` call and one `parse_ticks` call per demo (~2 s instead of ~15 s).

## Revisit if

Demoparser2 stops being maintained or loses the rating fields.
