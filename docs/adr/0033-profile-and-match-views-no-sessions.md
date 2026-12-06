# 0033. Profile and match views; no sessions

- Status: Accepted
- Date: 2026-12-06
- Amends: 0014, 0026, 0031

## Context

Until now matches were grouped into sessions (a new one after a gap of more than 4 hours, ADR 0014). Sessions set when the focus is re-checked (ADR 0026) and gave the second view, "your latest session" (ADR 0031).

The author finds that a session doesn't mean much in the game. The two units that do are the whole profile (every match the player has played) and one match (one map with one set of other players). The estimates behind the focus already pool all matches and shrink towards the reference (ADR 0025), and the focus already has a 7-day minimum before it can be overtaken (ADR 0026), so the session adds little stability of its own.

## Decision

- **Two views: profile and match.** The profile (ADR 0031) stays the home view. The second view is **one match**: its result and rating change, round by round, how the player's metrics in that match compare with their usual and with players near their rating, the focus metric in that match, and the rounds worth rewatching. Any match can be opened, not only the latest.
- **No sessions.** The concept is removed from the coaching logic, the views and the wording. `SESSION_GAP_HOURS` goes.
- **The focus is re-checked after every match**, replaying matches in order (ADR 0014's replay, per match instead of per session). The rules are unchanged otherwise: switch at once when solved; switch to an overtaking metric only once the focus is at least 7 days old.
- **Evidence rounds** come from the match being shown; the profile's focus shows them from the latest match that has any.
- **The profile's header** shows the latest matches (results and rating changes) instead of "since last session".
- **Commands.** `cs-coach match [N]` shows a match in the terminal (latest by default) and replaces `cs-coach debrief`; watch mode (now part of the web app, ADR 0032) refreshes the views after each match.
- **Rating change per match** (`rank_old` → `rank_new`, already in the raw layer, ADR 0022) is carried into the match object and shown in both views.

## Consequences

- The focus can now change in the middle of an evening if a metric is solved; overtaking still waits 7 days.
- The `Profile` object loses `session`; a new match object holds one match. Tests for focus replay are rewritten per match.
- The 30-match trial (roadmap 3.4) counts days played instead of sessions.
- The vision, `CLAUDE.md` and the README change with the code (roadmap 3.9).

## Revisit if

- The focus switches too often within a day, in which case a daily re-check is the next step.
