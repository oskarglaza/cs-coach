"""Metric definitions that are numbers, in one place. The runner writes them to `coach_settings`.

Changing one changes every derived metric, so treat a change like a code change: note it in the
ADR that owns it.
"""

from __future__ import annotations

from typing import Final

TRADE_WINDOW_S: Final = 4.0  # ADR 0021: reproduces Leetify's KAST on all checked matches
MOVING_SPEED: Final = 80.0  # u/s horizontal; spike 0001 G3 (per-weapon thresholds later)
FLASH_MIN_BLIND_S: Final = 1.0  # a blind shorter than this doesn't count as "flashed"
