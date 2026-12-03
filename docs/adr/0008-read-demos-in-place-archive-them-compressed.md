# 0008. Read demos in place; archive them compressed

- Status: Accepted
- Handover ref: D8
- Date: 2026-12-02

## Context

Valve expires demos and CS2 clears its replays folder. Re-parsing after parser fixes needs the original files. Users' files must never be touched.

## Decision

The tool reads `.dem` files where they are (auto-detected replays folder plus configured folders) and never moves, renames or deletes them. By default it archives each ingested demo as `<data_dir>/demos/<match_id>.dem.zst`. Archiving can be turned off in config.

## Consequences

- Data survives Valve's expiry and can be re-parsed.
- Disk cost: see the amendment.

## Revisit if

Disk use becomes a common complaint; review the friends' default in Phase 5.

## Amendment (2026-12-03, spike 0001)

zstd saves only ~31% on demos (ratio 0.69 at level 3, 0.65 at level 10), so an archived match costs ~140 MB, about 14 GB per 100 matches. Azulu decided to keep archiving on by default. Low-priority follow-up: show archive disk usage to the user, either always or when free space is low or the archive is large.
