# 0007. Identity and keys

- Status: Accepted
- Handover ref: D7
- Date: 2026-12-02

## Context

Demo file names and locations vary and change; ingestion must be idempotent.

## Decision

`match_id` is the lowercase hex SHA-256 of the `.dem` file. Players are identified by `steamid` (SteamID64, `BIGINT`). Rounds are keyed by `(match_id, round_num)`, `round_num` 1-based and excluding warm-up and knife rounds. Time is stored as `tick` (INT), with seconds derived where useful. A `(path, size, mtime)` cache avoids re-hashing.

## Consequences

- The same demo in two folders is ingested once.
- Spike 0001: hashing takes ~3 s per demo from an HDD, so the cache matters.

## Revisit if

Hashing becomes a noticeable share of ingestion time even with the cache.
