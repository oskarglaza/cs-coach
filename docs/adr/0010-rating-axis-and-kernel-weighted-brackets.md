# 0010. Rating axis and kernel-weighted brackets

- Status: Accepted
- Handover ref: D10
- Date: 2026-12-02

## Context

Hard rating bins are sparse and jumpy at their edges. Matchmaking already puts the reference near the user's rating.

## Decision

Each player-match carries the player's Premier rating from the demo (pre-match value; spike 0001 G1). Unrated or hidden players (rating 0) are excluded from reference distributions. The reference for a user at rating *r* is all player-matches in their own demos, weighted by a Gaussian kernel on rating difference (default bandwidth 2,000; tuned in Phase 3). "Bracket above" uses the same kernel centred at *r* + 2,500 and is shown only when its effective sample is large enough. The 5k colour bands are for display only.

## Consequences

- The reference degrades gracefully as the rating drifts.
- Unrated users: see the amendment.

## Revisit if

Kernel tuning in Phase 3 shows the bandwidth or offset doesn't work on real data.

## Amendment (2026-12-03, spike 0001)

The author was unrated in 7 of 8 sample demos, and every new user is unrated for their first 10 Premier wins. Decision (the author): when the user's own rating for a match is 0, centre that match's kernel on the median rating of the rated players in the lobby. The rating is the `rank` field, equal to the pre-match `rank_update.rank_old`; `rank_new` (post-match, including abandon penalties) is never used for references.
