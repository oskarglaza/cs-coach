"""Rounds a debrief points the user to (ADR 0026): where the metric's problem happened, with a
tick to jump to in the demo viewer (`demo_gototick`).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from typing import cast

import duckdb
from pydantic import BaseModel, ConfigDict

from cs_coach.coach.content import MetricDef


class EvidenceRound(BaseModel):
    model_config = ConfigDict(frozen=True)

    match_id: str
    map_name: str | None
    match_time: dt.datetime
    round_num: int
    side: str | None
    tick: int  # the user's death in the round, else the end of freeze time
    round_time_s: float  # seconds after freeze time ended
    count: int  # how much of the problem the round holds (1 for a flag)


def load_evidence(
    con: duckdb.DuckDBPyConnection, metric: MetricDef, match_ids: Sequence[str], n: int
) -> tuple[EvidenceRound, ...]:
    """Up to n of the user's rounds flagged by the metric's evidence column, in the given matches:
    the worst first, then the most recent."""
    if metric.evidence is None or not match_ids or n <= 0:
        return ()
    col = '"' + metric.evidence.replace('"', '""') + '"'
    rows = con.execute(
        f"""
        SELECT pr.match_id, m.map_name, m.match_time, pr.round_num, pr.side,
            coalesce(pr.first_death_tick, r.freeze_end_tick) AS tick,
            (coalesce(pr.first_death_tick, r.freeze_end_tick) - r.freeze_end_tick)
                / m.tickrate::DOUBLE AS round_time_s,
            CAST(pr.{col} AS BIGINT) AS n
        FROM fct_player_round AS pr
        JOIN stg_matches AS m USING (match_id)
        JOIN stg_rounds AS r USING (match_id, round_num)
        JOIN coach_settings AS s ON pr.steamid = s.user_steamid
        WHERE list_contains(?, pr.match_id) AND CAST(pr.{col} AS BIGINT) > 0
        ORDER BY n DESC, m.match_time DESC, pr.match_id DESC, pr.round_num
        LIMIT ?
        """,
        [list(match_ids), n],
    ).fetchall()
    return tuple(
        EvidenceRound(
            match_id=str(r[0]),
            map_name=None if r[1] is None else str(r[1]),
            match_time=cast(dt.datetime, r[2]),
            round_num=int(r[3]),
            side=None if r[4] is None else str(r[4]),
            tick=int(r[5]),
            round_time_s=float(r[6]),
            count=int(r[7]),
        )
        for r in rows
    )
