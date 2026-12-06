# 0026. Priority, sticky focus and the first debrief

- Status: Amended (2026-12-06: the profile is the home view; no sessions)
- Date: 2026-12-03

## Context

ADR 0025 gives a shrunk estimate and a standing per metric. Phase 3 then needs to turn those into one piece of advice: what matters most (ADR 0012), a focus that doesn't flip every session (ADR 0014), and a debrief whose items each go cause → drill → evidence → success criterion (ADR 0016). The rules below are first drafts to tune over a trial of real play (roadmap 3.4: 30 matches).

## Decision

- **Priority** = gap × impact.
  - The gap is measured on the standing scale (0–1, 1 = best whatever the metric's direction): gap = max(0, 0.5 − standing). Metrics with different units become comparable, and noise is already shrunk out.
  - Impact comes from `content/impact.toml`. It holds hand-set weights per rating band (0, 10,000 and 20,000 and up), each with a rationale, looked up at the reference centre.
- **Degenerate references give no advice.**
  - A rate nobody in the reference ever has (or everybody always has) gets no prior, so the metric is left out.
  - A continuous metric whose true spread estimates to 0 gets no standing, so its gap is 0.
- **Sessions.** The user's matches split wherever there are more than 4 hours between two matches.
- **Sticky focus by replay.** After each session, in order, using only matches up to it:
  - No focus yet: take the top priority, if it's at least 0.02.
  - Solved: once the focus metric's standing reaches 0.5 (the middle of the reference), switch at once. A just-solved metric isn't picked again in the same session.
  - Overtaken: after at least 7 days, switch if another metric's priority is at least 1.5 times the focus's.
  - Time comes from match timestamps, never the clock. All the numbers are in `coach/params.py`.
- **Trend.** Change in the focus metric's standing since the focus started: ±0.03 counts as improving or slipping. "New" during the session it was chosen.
- **Evidence.** Each metric names a column of `fct_player_round` (`evidence` in `metrics.toml`) that flags rounds worth reviewing. New columns support this: `is_untraded_death`, `is_death_with_damage_grenade` and `first_death_tick`.
  - The debrief lists up to 3 of the user's flagged rounds from the latest session, worst first.
  - Each round comes with the tick to type after `demo_gototick`: the user's death, else the end of freeze time.
- **Success criterion.** Reach the reference mean, which is when the focus counts as solved.
- **Debrief.** A Pydantic `Debrief` with code, content and schema versions. It contains:
  - the latest session's results;
  - the focus item: metric, week, trend, cause, drills, evidence and target;
  - the focus history;
  - every metric, highest priority first.
  The user's SteamID is not stored in it.
- **Terminal renderer** (`render/terminal.py`, Rich). Plain words, "players near your rating", percentiles only past the effective-sample bar, and "early estimate" labels.
  - Text is assembled in Python, not Jinja2 templates as ADR 0015 suggested. The stated reason, avoiding a new runtime dependency, was a misreading: ADR 0002 already approved Jinja2 (see its 2026-12-03 amendment). Python strings are enough for the terminal for now.
  - Revisit when wording needs to be edited without touching code.
- **CLI.** Plain `cs-coach` reads new demos, rebuilds and shows the debrief. `cs-coach debrief` shows it from the data already read, and rebuilds first when the stats were built for a different SteamID.
  - Instead of a first-run confirmation prompt (ADR 0017), the debrief ends with a one-line note naming the auto-detected Steam account and how to change it. No prompt, nothing to answer.
- **Drafts.** Drills (`content/drills.toml`) and impact weights are first drafts by Claude, to be reviewed by the author.

## Consequences

- The focus history is derived data: `rebuild` can't lose it, and the same demos give the same advice.
- First real debrief (the author, 8 matches):
  - The focus is trading, chosen after the 29 Nov session and kept because it is less than 7 days old.
  - Grenade damage now has a higher priority (about 0.10 against 0.05) but hasn't overtaken it under the 7-day rule.
  - This is the stickiness working as designed, and the first thing to judge in real play.

## Revisit if

- Real play shows the focus switching too often or too rarely (tune the 7 days and the 1.5 ratio).
- Solved at the reference median is too easy or too hard a bar.
- Impact weights make the coach push something that doesn't win rounds.

## Amendment (2026-12-06, the profile is the home view)

Priority, sessions, the sticky focus, evidence and the success criterion are unchanged. What changes is where they show: plain `cs-coach` now shows the player profile, with the focus as the first item of the plan, "up next", strengths, per-metric trends and the focus history. `cs-coach debrief` shows the latest session. The `Debrief` object is renamed `Profile`. See ADR 0031.

## Amendment (2026-12-06, no sessions)

The focus is re-checked after every match instead of after every session, and evidence rounds come from a match, not a session. The solved and overtaken rules, including the 7-day minimum, are unchanged. See ADR 0033.
