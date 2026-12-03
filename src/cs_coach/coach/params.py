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
