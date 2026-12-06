# 0031. The player profile is the home view

- Status: Amended (2026-12-06: match view instead of session view)
- Date: 2026-12-06
- Amends: 0016, 0026

## Context

Until now the coach's main output has been the debrief after each session (ADR 0016, ADR 0026), and the product vision described the MVP as "a text debrief after each session". In practice most of that debrief was already long-term: every metric is a shrunk estimate over all of the user's matches, compared with players near their rating (ADR 0025). Only the session results, the "this session" numbers and the evidence rounds came from the latest session.

The author wants the long-term view to lead. It rests on far more data than one match or one session, so it is steadier (principle 5, "Stable before clever") and it is where a long-term improvement plan belongs. A single session mostly tells you about noise.

## Decision

- **The player profile is the home view.** Plain `cs-coach` (and the new `cs-coach profile`) shows it. It has, in order:
  1. **Where you stand:** a header with the reference centre and how many matches and sessions it rests on.
  2. **Since last session:** one or two lines with that session's results. The full session view is a separate command (below).
  3. **Your plan:** the current focus, unchanged from ADR 0026 (cause, tips, drills, evidence rounds, goal), then **up next**: the next `N_UP_NEXT` metrics by priority, each worth at least `MIN_FOCUS_PRIORITY`. There is still one active focus at a time (principle 3); "up next" only shows the path.
  4. **Strengths:** metrics where the user's standing is at least `STRENGTH_STANDING`, best first, up to `N_STRENGTHS`, with "early estimate" where it applies.
  5. **All your stats:** every metric with the user's estimate, the reference mean, standing and a **trend**.
  6. **Focus history:** each past focus, with when it started and ended and whether it was solved or overtaken.
- **Per-metric trend.** The change in standing between now and before the user's last `PROFILE_TREND_MATCHES` matches (both shrunk estimates, each against the reference as it stood then). A change of at least `TREND_STANDING_DELTA` counts as improving or slipping. There is no trend until the user has more matches than the window. Derived by replay like the focus, so it obeys ADR 0014.
- **The session view stays, as a second view.** `cs-coach debrief` and watch mode (ADR 0004) show the latest session: its results, each metric in that session next to the user's usual and the reference, and the focus's evidence rounds from that session. It ends by pointing to `cs-coach profile`.
- **One object.** The coach's typed output (ADR 0016) is renamed from `Debrief` to `Profile`, in `coach/profile.py`. The latest session is part of it (`session`), so both views render from the same object and stay consistent. Renderers: `render_profile` and `render_session` in `render/terminal.py`.
- All the new numbers live in `coach/params.py`: `N_UP_NEXT = 2`, `N_STRENGTHS = 3`, `STRENGTH_STANDING = 0.6`, `PROFILE_TREND_MATCHES = 10`. First drafts, tuned with the others in 3.5.

## Consequences

- The vision's MVP output, its "Example post-session debrief" and the core loop now describe the profile. The static HTML report (roadmap 5.3) renders the profile first.
- The profile shows strengths as well as gaps, which the vision's example ("Keep doing") always had but the first debrief left out.
- Building the profile needs one extra assessment (the trend's earlier point) on top of the focus replay. Cheap at the sample sizes expected.
- Map and side breakdowns ("depth on demand", principle 7) fit the profile but are not part of this change.
- The 30-match trial (roadmap 3.4) runs with the profile as the home view. Its verdict should also say whether the profile, the "up next" list and the trends help.

## Revisit if

- Several active focuses turn out to work better than one with a queue.
- The trend window is too noisy or too slow to show change.

## Amendment (2026-12-06, match view instead of session view)

The second view shows one match, not the latest session, and the profile's header shows the latest matches instead of "since last session" (ADR 0033). The profile is shown in the local web app (ADR 0032) as well as the terminal.
