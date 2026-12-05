# 0029. Competitive demos count for the user, not for the reference

- Status: Accepted
- Date: 2026-12-05

## Context

ADR 0009 limited the MVP to Premier demos. The first beta tester's demos, added to the author's demo folder on 4 December, brought the first Competitive demos: 18 of the 42 demos read were skipped as Competitive and 1 as Wingman. The author appears in 8 of the 14 Competitive demos checked, so these are not only the tester's matches. ADR 0009 says to revisit "if Premier alone gives too few demos".

What the demos show (checked in `scratch/`, not committed):

- **Mode codes.** `comp_rank_type` is **12** for Competitive and **7** for Wingman. ADR 0009 and spike 0001 expected 6 for Competitive. `ingest/pipeline.py` maps 6 to "Competitive", so these demos are skipped with the unhelpful reason "mode code 12".
- **Same game.** Competitive is 5v5 MR12 with the same economy and rules as Premier. Every raw table and every metric works without change. The map pool differs (for example `de_cbble`), which no metric depends on.
- **Different rank.** In Competitive, `rank` is the per-map skill group (0–18; 0 = no skill group yet), not a CS Rating. In the 14 lobbies checked it ran from 0 to 9, with 3–8 players per lobby at 0. There is no official conversion to CS Rating, and too few players appear in both modes to estimate one.

## Decision

- **Ingest Competitive demos** (`comp_rank_type` 12) as well as Premier (11). They get the same raw files, with the same schema, so `SCHEMA_VERSION` doesn't change. Wingman (7, 2v2) and every other mode stay `skipped`, and the skip reason names the mode in words.
- **The user's own data includes Competitive matches.** Their rounds count towards the user's rates and per-round metrics (ADR 0025 "User's data"), towards sessions and the focus replay (ADR 0026), and can be picked as evidence rounds. Aim, movement, trading and utility habits are the same in either mode, and more of the user's own rounds means narrower estimates sooner.
- **The reference pool stays Premier-only.** Other players in a Competitive lobby have no CS Rating, so they can't be weighted by rating distance (ADR 0010) and are left out. A Competitive match never gives the reference centre (ADR 0025 "Centre"); the centre comes from the user's latest Premier match.
- **Staging.** `stg_player_matches` gains `mode` ∈ {`'premier'`, `'competitive'`}. `rating` is set only for Premier (as now: NULL when 0). The Competitive value goes in `skill_group` (NULL when 0). Downstream models filter on `mode`, not on `rank_type`.
- **Re-reading skipped demos.** Demos already in the manifest as `skipped` with a mode that is now read are read again on the next ingest, without the user doing anything. The `(path, size, mtime)` cache (ADR 0007) must not hide them.
- **Debrief.** The latest session's results mark Competitive matches as such. The debrief still says "players near your rating", because the reference is unchanged.

## Consequences

- The author's own sample grows by every Competitive match played, with no new dependency.
- Lobby-relative metrics (opening duels, being traded) depend on who you play against. In a weaker Competitive lobby the user's numbers may look better than they would at their Premier rating, and in a stronger one worse. Accepted for now: the reference stays honest, and only the user's side mixes lobbies. 3.4's verdict should say whether advice looked off after Competitive sessions.
- ADR 0009's "Premier only" scope is amended by this ADR; product vision §"Out of MVP scope" and the data contract in `CLAUDE.md` ("Only Premier demos … get raw files") change with the implementation.
- First run on real data (5 December): the 17 skipped Competitive demos still on disk were read on the next `cs-coach` run, and the debrief went from 14 to 23 of the author's matches while the centre stayed on his latest Premier rating. The mode is set per match in `stg_matches` (the most common `comp_rank_type`, as at ingest) and the codes live in `ingest/modes.py`.
- Skill groups are kept in staging, so a later secondary axis (product vision: "Competitive ranks as a secondary axis") needs no re-ingest.

## Revisit if

- Competitive matches bias the user's estimates enough to change the focus (compare the focus with and without them during 3.4).
- A user plays mostly Competitive and has no Premier rating to centre on. The first option is the lobby skill groups as a secondary axis, with its own reference pool.
