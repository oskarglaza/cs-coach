# Spike 0001: Phase 0 feasibility

*3 December 2026 · Phase 0 gates G1–G4 from `docs/handover.md`*

## Summary

| Gate | Result | One line |
|---|---|---|
| G1 Rating in the demo | **Pass** (confirmed against the in-game rating) | `rank` is each player's pre-match CS Rating; `comp_rank_type = 11` marks Premier; `rank_update` gives the post-match rating. |
| G2 Sizes and speed | **Pass**, with a D8 follow-up | 15 s per demo as written, about 2 s with batched parsing; Parquet ≈ 0.9 MB per match; `.dem.zst` saves only ~31%. |
| G3 Metric feasibility | **Pass for all Tier A metrics and two Tier B**; buy discipline still to define | Edge cases found and handled. K/D/A, ADR and KAST match Leetify on all 7 matches it still lists, with a 4 s trade window. |
| G4 One real question | **Answered**, with a small-sample caveat | Distance to the nearest teammate is the strongest signal; you're close to your lobbies overall. |

Both open decisions are settled (see the end): an unrated user's reference is centred on the lobby's median rating, and archiving stays on by default.

## Sample and set-up

- 8 Premier demos (19 Nov to 3 Dec 2026): Nuke ×3, Anubis ×2, Mirage, Dust II, Cache. 168 rounds, 80 player-matches, one overtime match (30 rounds), two 16-round matches, one surrender.
- Downloaded in CS2 and moved by hand to an NTFS HDD (`/mnt/g/CS-replays`). Each `.dem` comes with a `.dem.info` sidecar.
- Fedora, Ryzen 5 1600 (6 cores), 16 GB RAM; Python 3.13.18, demoparser2 0.42.2, DuckDB 2.0.1.
- Scripts: `spikes/extract_spike.py` (one demo → draft raw Parquet), `spikes/g2_run_all.py`, `spikes/g1_rating.py`, `spikes/g3_g4_metrics.py` (draft SQL models), `spikes/dem_info.py`. All output went to git-ignored `scratch/`.

## G1: rating in the demo — pass

- **Field.** `parse_ticks(["rank", "comp_rank_type", "comp_wins", "rank_if_win", "rank_if_loss", "rank_if_tie"])` works for all 10 players. `comp_rank_type` is `11` for every player in every demo, and `rank_update.rank_type_id` is `11` too. No non-Premier demos were in the sample, so the values for other modes are still unconfirmed (expected: 6 Competitive, 7 Wingman); D9's "skip non-Premier" check should be `comp_rank_type = 11`.
- **Pre-match.** The `rank` field equals `rank_update.rank_old` for **80 of 80** player-matches, so it's the rating *before* the match. `rank_update` (fired at match end) also has `rank_new`, `rank_change` and `num_wins`. `rank_if_win/loss/tie` are the projected outcomes.
- **Stable within a match.** The value doesn't change during the match, except when a player disconnects: their row then reads 0 at later ticks. Take it at the first `round_freeze_end`, or straight from `rank_update.rank_old`.
- **Unrated players.** Rating 0 means unrated: 24 of 80 player-matches. 23 of the 24 have fewer than 10 Premier wins (the placement threshold); one has 20 wins and is presumably hidden or decayed. When a player gets placed, `rank_update` shows `rank_old = 0` and `rank_change = 0` (not the gained amount).
- **Abandon penalty.** One disconnecting player shows `rank_change = −1000`. Use `rank` (pre-match) for references, never `rank_new`.
- **Ratings seen:** 1,000 to 5,542 (all grey band). Typical change ±100–150; placement 1,504–1,569.
- **You were unrated in 7 of the 8 demos** (1 to 9 Premier wins); you were placed at 1,557 after your 10th win (29 Nov, Nuke) and started the 3 Dec match at 1,457. See decision 1 below.
- **Confirmed in game.** The author checked the 3 Dec Nuke match: **1,457 → 1,353**, as the demo says.

### Match timestamp

The `.dem` header has no date, and file mtimes are download times. The `.dem.info` sidecar (protobuf `CDataGCCStrike15_v2_MatchInfo`) has `matchtime` (unix seconds) in field 2, and field 5 repeats once per round. `spikes/dem_info.py` reads it with a 40-line varint reader, no protobuf dependency. Sessions (D14) need this, so ingestion should record it and fall back to file mtime (flagged) when there is no `.info` file.

## G2: sizes and speed — pass, D8 needs a look

| Measure | Min | Median | Max |
|---|---|---|---|
| `.dem` size | 127 MB | 197 MB | 331 MB |
| SHA-256 (NTFS HDD, cold) | | 2.8 s | |
| Parse, ~25 separate passes (as written) | 10.0 s | 15.1 s | 22.2 s |
| Parse, one batched `parse_events` + one `parse_ticks` (largest demo) | | | **2.2 s** |
| Peak memory, separate passes | 600 MB | 723 MB | 1,073 MB |
| Peak memory, batched (largest demo) | | | 696 MB |
| Parquet per match (zstd) | 635 KB | 892 KB | 1,384 KB |
| Share of Parquet that is 4 Hz positions | | 81% | |
| `.dem.zst` ratio, level 3 (0.7 s) | | 0.689 | |
| `.dem.zst` ratio, level 10 (3.9 s) | | 0.646 | |

- **Batch the parser calls.** Each `parse_event` call is a full pass over the file (~0.4 s). Phase 1's `extract.py` should make one `parse_events([...])` call and one `parse_ticks` call per demo. Then even 100 demos take a few minutes, and memory stays under 1 GB.
- **Raw layer is tiny.** About 90 MB per 100 matches. 4 Hz positions are most of it; full-resolution windows before deaths would add a little.
- **Archiving is expensive.** Demos are already dense, so zstd only saves ~31%: about 140 MB per archived match, roughly **14 GB per 100 matches**. That's fine for you, but a lot to put on a friend's disk without asking. See decision 2.
- **Install size.** demoparser2 depends on numpy, pandas, polars and pyarrow (all with wheels, so D2 holds), which adds roughly 300 MB to the environment. Worth knowing for the Phase 5 install path.

## G3: metric feasibility — pass for Tier A, partial for Tier B

The draft SQL (`spikes/g3_g4_metrics.py`) computes every metric below for all 80 player-matches in about 1 s.

| Metric | Computable | Notes |
|---|---|---|
| ADR | Yes | `player_hurt.dmg_health` is **uncapped** (up to 500); real damage = drop in health (`lag(health) − health`). Excludes team and world damage. |
| KAST % | Yes | Kill, assist (incl. flash assist), survived, or traded within **4 s** (see validation). "Survived" ignores deaths after the round ended. |
| Opening duels (by side) | Yes | First non-team, non-world kill of the round. |
| Traded-death rate | Yes | 4 s window, converted with the engine tickrate (64, derived from `game_time`). Lobby median 13%: low, but two independent queries agree. |
| Trade-kill rate | Yes | Denominator needs refining: count only teammate deaths while you were alive and nearby. |
| Deaths at man advantage | Yes | D13 snapshot at `tick − 1` (alive per side, HP, equipment, inventory). |
| Utility thrown per round, by type | Yes | Detonation events: HE, flash, smoke, molotov/incendiary (`inferno_startburn`), decoy. |
| Utility damage per round | Yes | HE + `inferno` + `molotov` weapons, capped like ADR. Low at this rating (lobby median 0.3). |
| Enemies / team flashed per flash | Yes | `player_blind` with duration ≥ 1 s. `entityid` links a blind to its flashbang if needed. |
| Flash assists | Yes | `player_death.assistedflash`; rare (9 in 1,230 kills). |
| Headshot % | Yes | |
| Unused utility at death | Yes (Tier B) | Victim inventory at `tick − 1`; grenades appear under their display names. |
| Shooting while moving | Yes (Tier B) | Velocity is only available **inside events** (`weapon_fire` + `velocity_X/Y`), not in `parse_ticks` at a single tick. Threshold for the spike: 80 u/s horizontal; needs a per-weapon threshold. |
| Buy discipline | Data yes, definition no | GOTV demos have **no purchase event**. Per-player economy (`balance`, `cash_spent_this_round`, `current_equip_value`, inventory) at freeze end and `buytime_ended` is captured; "out of sync with team" still needs defining. |
| Time-to-damage / crosshair placement (Tier C) | Possibly | `approximate_spotted_by`, `pitch` and `yaw` all parse. Not attempted. |

### Edge cases found

| Case | Seen | Handling |
|---|---|---|
| Warm-up / knife rounds | None: downloaded Premier demos start at `begin_new_match` | Still filter on `is_warmup_period`. `round_start.round` and `round_end.round` both run 1..N and match. |
| Overtime | 1 match (30 rounds) | Nothing special needed so far. |
| Half-time side switch | Every match | Side always comes from `team_num` at the event tick (2 = T, 3 = CT), never from the starting side. |
| Disconnects | 60 disconnect events; 4 player-matches missing rounds | Rounds played per player from position samples, not the match total. Rating read before the disconnect. |
| Bots | None | Keep a filter (`steamid` null or 0). |
| World / self kills (bomb, fall, `world`) | 39 of 1,230 | Excluded from kills, trades and openings, but **counted as deaths** (as the scoreboard and Leetify do). Rates that are about enemies (traded deaths, deaths at advantage) use deaths to enemies only. |
| Team kills | 4 | Excluded from trades and openings. |
| Assist on a teammate's death | 1 for the author | The game credits an assist when you damaged a teammate who then died to the enemy. Not counted, matching Leetify. |
| Kills after round end | 42 | Counted to the round they happen in, by tick window. Not a death for KAST "survived". |
| Surrender | 1 (`ct_surrender`) | Short match; fine. |
| Weapon names | Three schemes: `ak47` (kills, damage), `weapon_ak47` (`weapon_fire`), `"AK-47"` / `"Smoke Grenade"` (inventory) | Normalise to one id in `stg_*`. |
| `round_officially_ended` | Fires twice for some rounds | Don't use it; take `round_start` / `round_freeze_end` / `round_end`. |

### External validation against Leetify — pass

The author compared his own numbers with Leetify. Leetify's history no longer has the 19 Nov match, so 7 matches were checked. The first comparison found three kinds of difference:

- **Deaths +1** (29 Nov Nuke, 29 Nov Cache): the author died to the bomb explosion. The spike had excluded world deaths from the death count; they now count.
- **Assists +1** (3 Dec): the extra assist was damage on a teammate who was then killed. It's now excluded.
- **KAST on Dust II, 56% vs 44%** (2 rounds of 16): both rounds were "traded" deaths where the killer died 4.4 s and 4.6 s later. Testing windows from 2 to 5 s, **only 4 s reproduces Leetify on all 7 matches**. At 3–3.5 s the 3 Dec match drops to 70% (one trade lands between 3.5 and 4 s); at 5 s Dust II stays at 56%. So Leetify's window is somewhere from 4.0 s up to 4.4 s, and we use 4 s.

After the fixes (spike numbers; Leetify's in brackets where they differ):

| Match (CET, UTC+1) | Map | Rounds | K | D | A | ADR | KAST |
|---|---|---|---|---|---|---|---|
| 19 Nov 02:31 | Nuke | 21 | 19 | 15 | 3 | 86.9 (not in Leetify) | 76.2% |
| 29 Nov 02:05 | Anubis | 22 | 10 | 16 | 1 | 62.3 (62) | 59.1% (59%) |
| 29 Nov 17:06 | Mirage | 16 | 12 | 10 | 3 | 70.8 (70) | 75.0% |
| 29 Nov 17:32 | Dust II | 16 | 7 | 14 | 4 | 66.4 (67) | 43.8% (44%) |
| 29 Nov 18:45 | Anubis | 19 | 18 | 10 | 3 | 74.4 (74) | 89.5% (89%) |
| 29 Nov 21:32 | Cache | 23 | 20 | 15 | 5 | 74.7 (74) | 78.3% (78%) |
| 29 Nov 22:21 | Nuke | 21 | 17 | 15 | 3 | 91.9 (91) | 76.2% (76%) |
| 3 Dec 02:17 | Nuke | 30 | 26 | 20 | 3 | 86.5 (86) | 73.3% (73%) |

ADR is within 1 of Leetify everywhere (Leetify seems to round down). Leetify's Dust II deaths weren't reported; the spike counts 14 there because of a `world` death after the surrender.

## G4: when do you die untraded?

Across the 8 matches you died 111 times to enemies (115 counting the bomb and other world deaths). With the 4 s window, **about 89% of those deaths were untraded**, against about 87% for the other players in the same lobbies. Trading is rare at this rating for everyone, so the question is *when* your deaths are unrecoverable.

- **Distance to the nearest teammate is the clearest signal.** Deaths with a teammate within 500 units were traded 24% of the time; beyond 1,000 units, never (0 of 28; lobby 4%). **46 of your 111 deaths (41%)** came with no teammate within 1,000 units or as the last player alive (lobby: 37%).
- **T side.** 70 of your 111 deaths were on T. Your most common untraded situation: T side, even numbers, nearest teammate 500–1,000 units away (9 deaths). That reads like entering or holding a little too far ahead of the team to be traded.
- **Mid-round (20–45 s after freeze end).** 93% untraded for you vs 85% for the lobby, over 57 deaths. That's where most of your deaths happen.
- **Opening deaths** are rare for you (7 in 8 matches; lobby median 2 per match), so this isn't about dry-peeking at the start.

**Caveat.** 111 deaths over 8 matches is a small sample. Most of the user-vs-lobby differences above are within noise. This is exactly what D11's shrinkage and the "early estimate" label are for. Treat this as a first taste of the coach, not advice yet.

## Draft raw schema (input to the Phase 1 data contract)

One Parquet file per demo per table; `match_id` on every row; SteamIDs cast to `BIGINT` in `stg_*`.

| Table | Grain | Source | Key columns |
|---|---|---|---|
| `matches` | match | `parse_header`, `.dem.info` | map, server, patch version, `match_time` (+ source flag), tickrate (derived) |
| `player_matches` | player × match | `parse_ticks` at first freeze end, `parse_player_info`, `rank_update` | steamid, name, `team_num` at start, `rating` (= `rank`), `rating_type` (= `comp_rank_type`), `comp_wins`, `rank_if_*`, `rating_after`, `rating_change` |
| `rounds` | round | `round_start`, `round_freeze_end`, `round_end` | `round_num`, start / freeze-end / end ticks, winner side, reason |
| `kills` | kill | `player_death` + player XYZ and team + game-rules props | attacker, victim, assister, flash assist, headshot, weapon, positions, `is_bomb_planted` |
| `kill_state` | player × kill | `parse_ticks` at kill tick − 1 | team, health, armour, alive, equipment value, inventory, defuser (round state and death inventory both derive from this) |
| `damages` | hit | `player_hurt` | raw and capped damage (capping in SQL), hitgroup, weapon |
| `shots` | shot | `weapon_fire` + velocity, XYZ, pitch/yaw, scoped | |
| `grenades` | detonation | 5 detonate/start events | type, thrower, XYZ, `entityid` (throw trajectories via `parse_grenades` not needed yet) |
| `blinds` | blind | `player_blind` | thrower, victim, duration, `entityid` |
| `bomb_events` | event | 7 bomb events | type, player, site |
| `player_round_economy` | player × round × {freeze end, buy-time end} | `parse_ticks` | balance, cash spent, equipment value, inventory (stands in for `purchases`, which GOTV demos don't have) |
| `positions` | player × tick at 4 Hz | `parse_ticks` | XYZ, yaw, pitch, health, alive, team |
| `manifest` | demo file | ingestion | as in CLAUDE.md, plus `has_info_file` |

Dropped from the CLAUDE.md draft: `purchases` (no event), `round_officially_ended`. Not needed yet: `item_pickup`, `player_team`, `player_disconnect` (kept in the spike for edge-case checks).

## Decisions (3 December 2026)

1. **Reference centre while the user is unrated: the lobby's median rating.** You had no visible rating in 7 of 8 demos, and every new user is unrated for their first 10 Premier wins. For a match where the user's own rating is 0, centre the kernel on the median rating of the rated players in that lobby (matchmaking already put the user there). Unrated players should become rarer as you play more. This amends D10.
2. **Archive default (D8): keep archiving on.** About 140 MB per match is acceptable. Later, and low priority: show the user how much disk the archive uses, either always or only when free space is low or the archive is large.
3. **Trade window: 4 s** (confirmed by the author) for traded deaths, trade kills and KAST, because it reproduces Leetify. Users will compare our numbers with Leetify's, so they should agree.
