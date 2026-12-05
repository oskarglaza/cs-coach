# 0024. Validate metrics against an independent parser

- Status: Accepted
- Date: 2026-12-03

## Context

Spike 0001 checked our numbers against Leetify by hand, on 7 matches and the user only. That doesn't scale, can't re-check old matches (Leetify's history drops them) and says nothing about the other nine players, whose numbers form the reference pool (ADR 0010). A parser that shares nothing with demoparser2 can check every player in every demo, offline and reproducibly.

Options considered:

- **Leetify Public API.** Recent matches only, no KAST, and its terms allow caching for at most 8 hours and forbid building datasets. Useful later as a light check on what users see; not the main reference.
- **awpy.** Built on demoparser2, so it would repeat our parser's mistakes.
- **CS Demo Manager's analyser, `csda`** (MIT, Go, its own parser). Every demo, every player, KAST included, JSON output, no database.

## Decision

`tests/test_validation_csda.py` runs `csda` on every ingested demo and compares all ten players with `fct_player_match` and `fct_player_round`. Like the other real-data checks it is opt-in: it runs only when `CS_COACH_TEST_DATA_DIR` is set and the binary is at `bin/csda` (git-ignored) or `CS_COACH_CSDA`.

- `csda` is a developer tool, never a runtime dependency. Running an external program is fine in a developer test; ADR 0001's no-shelling-out rule is about the app.
- Kills and damage use `csda`'s totals, where its definitions are ours. ADR uses its value too, for players who played every round (`csda` divides by all rounds of the match, we by rounds played).
- Deaths come from `csda`'s totals. Assists, KAST, traded deaths and trade kills are rebuilt from its kill list with our rules, because `csda` defines them differently:
  - a trade window of under 5 s, within a round (ours: 4 s, may cross the round end, ADR 0021);
  - assists on a teammate's death and on team kills count (ours: neither, spike 0001);
  - a death after the round end, such as to the bomb, means the player didn't survive (ours and Leetify's: they survived).
- `csda`'s output stays in pytest's temporary folder, and failures name players by position, not SteamID (ADR 0018).

## Consequences

- First run (8 demos, 80 player-matches, `csda` 1.16.0): kills, damage, ADR, assists, KAST and trades agree everywhere. The only difference was disconnects (below); after that fix, everything agrees.
- **Leaving the server isn't a death** (decided by the author on 3 Dec 2026). CS2 logs a player leaving as a `world` self-kill on the tick of the disconnect event. We counted it as a death, and mid-round as not surviving; `csda` drops it. That was 17 deaths across the 8 demos, including the user's 14th death on Dust II in spike 0001 (now 13), and 2 KAST rounds. `stg_kills` now drops a `world` self-kill that has a disconnect for the same player on the same tick. Other world and self deaths (bomb, fall, own molotov) still count, as spike 0001 decided.
- The check costs about 20 s for 8 demos (4 `csda` processes at a time).

## Revisit if

`csda` changes its definitions or output, or a second reference (Leetify API) disagrees with it.

## Amendment (2026-12-05, 38 demos)

With the first beta tester's demos and Competitive demos (ADR 0029), 38 demos and 380 player-matches. Three differences turned up, each in how a match or round ends, and each fixed to agree with `csda` and the scoreboard:

- **Deaths after the match is over don't count.** When the bomb wins the last round, players can die to the blast a few ticks after the round end. `stg_kills` drops deaths after the last round's end. Deaths after any other round's end still count, as before.
- **An event on a round's first tick belongs to the round before.** A 4 HP hit landed on the tick the next round started, before the respawn. Counted in the new round, it made the victim's next hit look 4 HP smaller, because damage is the drop in health since the previous hit. Kills, damage, shots, blinds and grenades now join the round whose start they follow strictly. Bomb events don't: the bomb is handed out on that tick.
- **A surrender in freeze time is still a round.** The round has no freeze end, so its freeze time ends with the round, as in `csda` and on the scoreboard.

The check also skips demos that have been moved since they were read.
