"""Numbers that steer the coaching logic, in one place. Each is owned by the ADR named beside it;
treat a change like a code change and note it there. Tuned on real data in Phase 3.
"""

from __future__ import annotations

from typing import Final

KERNEL_BANDWIDTH: Final = 2000.0  # ADR 0010: Gaussian kernel sigma on CS Rating
BRACKET_ABOVE_OFFSET: Final = 2500.0  # ADR 0010: centre of the "bracket above" reference
MIN_REFERENCE_ESS: Final = 50.0  # ADR 0011: Kish effective sample needed to show percentiles
EARLY_ESTIMATE_WEIGHT: Final = 0.5  # ADR 0011: "early estimate" until personal weight reaches this
MAX_PRIOR_STRENGTH: Final = 1000.0  # ADR 0025: cap on prior strength when the spread looks ~0

# Sessions and sticky focus (ADR 0014, ADR 0026). First drafts, tuned on real play.
SESSION_GAP_HOURS: Final = 4.0  # ADR 0014: a longer gap between matches starts a new session
MIN_FOCUS_PRIORITY: Final = 0.02  # below this nothing is worth focusing on
FOCUS_MIN_DAYS: Final = 7.0  # a focus is kept at least this long unless it's solved
FOCUS_SOLVED_STANDING: Final = 0.5  # solved once the estimate reaches the reference median
FOCUS_OVERTAKE_RATIO: Final = 1.5  # another metric must beat the focus's priority by this much
TREND_STANDING_DELTA: Final = 0.03  # standing change that counts as "trending" up or down
N_EVIDENCE_ROUNDS: Final = 3  # rounds to review per debrief item

# The player profile (ADR 0031). First drafts, tuned with the rest in 3.5.
N_UP_NEXT: Final = 2  # metrics shown as "up next" after the focus
N_STRENGTHS: Final = 3  # strengths shown at most
STRENGTH_STANDING: Final = 0.6  # standing (1 = best) from which a metric counts as a strength
PROFILE_TREND_MATCHES: Final = 10  # each metric's trend compares now with this many matches ago
