"""The reference pool (ADR 0010): the other players in the user's own Premier lobbies, weighted by
how close their rating is to the user's. The user's Competitive matches count for the user only:
their lobbies have skill groups, not CS Ratings, so they give neither reference rows nor a centre
(ADR 0029).

Reading from `coach.duckdb` happens here; everything after `load_player_matches` is pure Python
over the rows it returns, so the coaching logic can be tested without a database.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from statistics import median
from typing import Any, cast

import duckdb

from cs_coach.coach import params
from cs_coach.coach.content import Content
from cs_coach.coach.shrinkage import kish_ess


@dataclass(frozen=True)
class PlayerMatch:
    """One player in one match: the columns the metrics need, and, for per-round metrics, the
    sample variance of the per-round values within the match (None below 2 rounds)."""

    match_id: str
    steamid: int
    is_user: bool
    rating: int | None  # pre-match CS Rating; None = unrated, hidden or not Premier
    match_time: dt.datetime
    values: Mapping[str, float]
    round_var: Mapping[str, float | None]
    mode: str = "premier"  # 'premier' or 'competitive'

    @property
    def is_premier(self) -> bool:
        return self.mode == "premier"

    @property
    def order_key(self) -> tuple[dt.datetime, str]:
        """Chronological order of matches; the match id breaks ties (ADR 0014)."""
        return (self.match_time, self.match_id)


@dataclass(frozen=True)
class Weighted:
    row: PlayerMatch
    w: float


@dataclass(frozen=True)
class Reference:
    centre: float
    bandwidth: float
    rows: tuple[Weighted, ...]

    @property
    def ess(self) -> float:
        return kish_ess([r.w for r in self.rows])


def kernel_weight(rating: float, centre: float, bandwidth: float) -> float:
    return math.exp(-0.5 * ((rating - centre) / bandwidth) ** 2)


def user_rows(rows: Iterable[PlayerMatch]) -> list[PlayerMatch]:
    return sorted((r for r in rows if r.is_user), key=lambda r: r.order_key)


def match_centre(rows: Sequence[PlayerMatch], match_id: str) -> float | None:
    """Where a match puts the user on the rating axis (ADR 0010 amendment): the user's own
    pre-match rating, or, when unrated, the median rating of the rated players in the lobby.
    Competitive matches have no centre (ADR 0029)."""
    in_match = [r for r in rows if r.match_id == match_id and r.is_premier]
    for r in in_match:
        if r.is_user and r.rating is not None:
            return float(r.rating)
    rated = [r.rating for r in in_match if not r.is_user and r.rating is not None]
    return float(median(rated)) if rated else None


def centre_match(rows: Sequence[PlayerMatch]) -> PlayerMatch | None:
    """The user's row in their latest match that has a centre (ADR 0025)."""
    for r in reversed(user_rows(rows)):
        if match_centre(rows, r.match_id) is not None:
            return r
    return None


def current_centre(rows: Sequence[PlayerMatch]) -> float | None:
    """The centre of the user's latest match that has one (ADR 0025)."""
    r = centre_match(rows)
    return None if r is None else match_centre(rows, r.match_id)


def build_reference(
    rows: Iterable[PlayerMatch],
    centre: float,
    bandwidth: float = params.KERNEL_BANDWIDTH,
) -> Reference:
    """Every rated Premier player-match except the user's own, with its kernel weight
    (ADR 0010, 0025, 0029)."""
    pool = sorted(
        (r for r in rows if not r.is_user and r.is_premier and r.rating is not None),
        key=lambda r: (*r.order_key, r.steamid),
    )
    return Reference(
        centre=centre,
        bandwidth=bandwidth,
        rows=tuple(
            Weighted(r, kernel_weight(float(cast(int, r.rating)), centre, bandwidth)) for r in pool
        ),
    )


# --- loading ---------------------------------------------------------------------------------


def load_player_matches(
    con: duckdb.DuckDBPyConnection, content: Content, *, up_to_match: str | None = None
) -> list[PlayerMatch]:
    """Every player-match in `fct_player_match`, with the columns `content`'s metrics need.

    `up_to_match` keeps only that match and the ones before it, so a past debrief can be
    replayed with the data it had then (ADR 0014).
    """
    columns = sorted({c for m in content.metrics for c in (m.numerator, m.denominator)})
    per_round = sorted({m.numerator for m in content.metrics if m.kind == "continuous"})

    where, args = "", list[Any]()
    if up_to_match is not None:
        where = (
            "WHERE (match_time, match_id) <= "
            "(SELECT (match_time, match_id) FROM stg_matches WHERE match_id = ?)"
        )
        args.append(up_to_match)

    select = ", ".join(f"CAST({_ident(c)} AS DOUBLE)" for c in columns)
    cur = con.execute(
        f"SELECT match_id, steamid, coalesce(is_user, false), rating, match_time, mode, {select} "
        f"FROM fct_player_match {where} ORDER BY match_time, match_id, steamid",
        args,
    )
    found = cur.fetchall()

    variances: dict[tuple[str, int], dict[str, float | None]] = {}
    if per_round:
        var_select = ", ".join(f"var_samp(CAST({_ident(c)} AS DOUBLE))" for c in per_round)
        var_rows = con.execute(
            f"SELECT match_id, steamid, {var_select} FROM fct_player_round GROUP BY ALL"
        ).fetchall()
        for vr in var_rows:
            variances[(str(vr[0]), int(vr[1]))] = {
                c: (None if v is None else float(v)) for c, v in zip(per_round, vr[2:], strict=True)
            }

    out: list[PlayerMatch] = []
    for r in found:
        key = (str(r[0]), int(r[1]))
        out.append(
            PlayerMatch(
                match_id=key[0],
                steamid=key[1],
                is_user=bool(r[2]),
                rating=None if r[3] is None else int(r[3]),
                match_time=cast(dt.datetime, r[4]),
                values={c: float(v or 0.0) for c, v in zip(columns, r[6:], strict=True)},
                round_var=variances.get(key, dict.fromkeys(per_round)),
                mode=str(r[5]),
            )
        )
    return out


def _ident(name: str) -> str:
    """Column names come from content files, so quote them rather than trust them."""
    return '"' + name.replace('"', '""') + '"'
