# 0027. Tips apart from drills; impact weights per Premier colour band

- Status: Accepted
- Date: 2026-12-03

## Context

The author reviewed the draft drills and impact weights (ADR 0026, roadmap 3.3).

- **Drills.** Three of the eight drills had 0 minutes: "play the second player", "hold, don't peek" and "a grenade before every planned fight". They aren't practice, they are advice to absorb during normal matches. Advice like that could later show up in other places (after a match, a tip queue on a home screen), with pictures and tailored to the player, so it shouldn't be tied to the drill format.
- **Bands.** The author set the impact bands to the Premier colour bands, starting at 1,000, the in-game minimum.
- **Weights.** The author left the weights to Claude's knowledge of how the game is coached, as starting assumptions until a win-probability model can replace them (Phase 6, ADR 0012).

## Decision

- **Tips are their own content type** in `content/tips.toml` (`id`, `name`, `text`). Metrics link to them with `tips = [...]` next to `drills`.
- **Drills are practice only:** `minutes` must be at least 1.
- **Every metric has at least one tip and one drill.** The debrief shows the focus's tips under "In your next matches", then its drills under "Practice".
- **Bands follow the Premier colours.** `band_starts = [1000, 5000, 10000, 15000, 20000, 25000, 30000]`: grey, light blue, blue, purple, pink, red and gold. A rating below the first start uses the first band. The loader only requires increasing starts and one weight per band.
- **Impact weights per band**, each with its rationale in `impact.toml`. They only matter relative to each other within a band:

  | Metric | Grey | Light blue | Blue | Purple | Pink | Red | Gold |
  |---|---|---|---|---|---|---|---|
  | Rifle shots while moving | 1.0 | 1.0 | 0.85 | 0.7 | 0.55 | 0.45 | 0.35 |
  | Deaths your team traded | 0.7 | 0.75 | 0.85 | 0.9 | 0.9 | 0.9 | 0.9 |
  | Opening duels won | 0.5 | 0.55 | 0.6 | 0.7 | 0.75 | 0.8 | 0.85 |
  | Deaths holding grenades | 0.4 | 0.45 | 0.55 | 0.65 | 0.7 | 0.7 | 0.7 |
  | Grenade damage per round | 0.3 | 0.35 | 0.45 | 0.55 | 0.6 | 0.65 | 0.7 |

- **The pattern behind the weights:**
  - Mechanics (stopping before shooting) decide most fights at low ratings and separate players less higher up.
  - Trading matters at every level, and more once teammates play together.
  - Opening duels and utility gain weight as rounds become more structured and get punished for being played without them.

## Consequences

- With 11 matches (centre about 1,650, grey), the focus history is: rifle shots while moving (from the first session, 19 Nov), solved on 3 Dec, then grenade damage. Trading now has a higher priority but hasn't overtaken under the 7-day rule.
- A first focus can come from a single match. Worth judging in the two weeks of play (roadmap 3.4) and possibly tuning (3.5), for example a minimum number of matches before the first focus.
- Showing tips outside the debrief (after a match, a tip queue, pictures, tailoring) is a later task.

## Revisit if

- Real play shows the coach pushing something that doesn't win rounds at the player's level.
- Phase 6 gives a data-driven impact definition.
