"""Game modes, as the demo's `comp_rank_type` names them, and which ones cs-coach reads.

Premier (spike 0001) and Competitive (ADR 0029) are read: Competitive counts for the user's own
data but not for the reference pool. Every other mode is recorded in the manifest as skipped.
`models/sql/macros.sql` (`mode_of`) repeats these codes for the models.
"""

from __future__ import annotations

PREMIER = 11
COMPETITIVE = 12
WINGMAN = 7

READ = frozenset({PREMIER, COMPETITIVE})
NAMES = {0: "an unranked mode", PREMIER: "Premier", COMPETITIVE: "Competitive", WINGMAN: "Wingman"}


def is_read(rank_type: int | None) -> bool:
    return rank_type in READ


def skip_reason(rank_type: int | None) -> str:
    name = NAMES.get(rank_type) if rank_type is not None else None
    what = name or f"a game mode cs-coach doesn't know (code {rank_type})"
    return f"{what} match; only Premier and Competitive matches are read"
