"""The debrief (ADR 0016): everything a renderer needs, as one typed, JSON-serialisable object.

`build_debrief` reads `coach.duckdb` once, replays the focus history and assembles the result.
Every item follows cause -> tips and drills -> evidence rounds -> success criterion (CLAUDE.md).
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Sequence
from typing import Literal, cast

import duckdb
from pydantic import BaseModel, ConfigDict

from cs_coach import __version__
from cs_coach.coach import params
from cs_coach.coach.content import Content, Drill, MetricDef, Tip
from cs_coach.coach.estimate import MetricEstimate
from cs_coach.coach.evidence import EvidenceRound, load_evidence
from cs_coach.coach.focus import FocusPeriod, Session, replay
from cs_coach.coach.reference import PlayerMatch, centre_match, load_player_matches
from cs_coach.ingest import raw

Trend = Literal["new", "up", "down", "flat"]


class MatchResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    match_id: str
    map_name: str | None
    match_time: dt.datetime
    rounds_won: int
    rounds_lost: int
    mode: str = "premier"  # or 'competitive' (ADR 0029)

    @property
    def result(self) -> Literal["W", "L", "D"]:
        if self.rounds_won == self.rounds_lost:
            return "D"
        return "W" if self.rounds_won > self.rounds_lost else "L"


class MetricLine(BaseModel):
    """One metric as the user should see it. Rates are 0-1; continuous metrics are per round."""

    model_config = ConfigDict(frozen=True)

    metric_id: str
    name: str
    unit: str
    kind: Literal["rate", "continuous"]
    direction: Literal["higher", "lower"]
    estimate: float
    raw: float | None
    session_raw: float | None  # the latest session alone, unshrunk
    reference_mean: float
    percentile: float | None  # gated on the reference's effective sample (ADR 0011)
    standing: float | None  # 1 = best
    is_early: bool
    priority: float


class FocusItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    metric: MetricLine
    since: dt.datetime
    week: int  # 1 = the first week of this focus
    trend: Trend
    start_estimate: float
    cause: str  # what the metric means and why it matters, for a beginner
    tips: tuple[Tip, ...]  # advice for the next matches
    drills: tuple[Drill, ...]  # practice
    evidence_note: str
    evidence: tuple[EvidenceRound, ...]
    target: float  # success criterion: reach the reference mean


class Debrief(BaseModel):
    model_config = ConfigDict(frozen=True)

    code_version: str
    content_version: str
    schema_version: int
    centre_rating: float
    is_user_rated: bool  # False: the centre is the lobby median (ADR 0010 amendment)
    n_matches: int
    n_sessions: int
    reference_ess: float
    session: tuple[MatchResult, ...]  # the latest session's matches
    focus: FocusItem | None
    focus_history: tuple[FocusPeriod, ...]
    metrics: tuple[MetricLine, ...]  # highest priority first


def build_debrief(con: duckdb.DuckDBPyConnection, content: Content) -> Debrief | None:
    """None when there's nothing to coach on yet: no user matches, or nobody rated in them."""
    rows = load_player_matches(con, content)
    r = replay(content, rows)
    if r.assessment is None or not r.sessions:
        return None
    a = r.assessment
    latest = r.sessions[-1]
    estimates = {e.metric_id: e for e in a.estimates}
    priority = {p.metric_id: p.priority for p in r.priorities}
    session_rows = [x for x in rows if x.is_user and x.match_id in set(latest.match_ids)]

    lines = tuple(
        _line(content.metric(p.metric_id), estimates[p.metric_id], session_rows, priority)
        for p in r.priorities
    )
    focus = None
    if r.focus is not None:
        line = next(x for x in lines if x.metric_id == r.focus.metric_id)
        focus = _focus_item(con, content, r.focus, line, latest)

    centred_on = centre_match(rows)  # the latest Premier match, not a Competitive one (ADR 0029)
    return Debrief(
        code_version=__version__,
        content_version=content.version,
        schema_version=raw.SCHEMA_VERSION,
        centre_rating=a.centre,
        is_user_rated=centred_on is not None and centred_on.rating is not None,
        n_matches=a.n_user_matches,
        n_sessions=len(r.sessions),
        reference_ess=a.reference_ess,
        session=_results(con, latest.match_ids),
        focus=focus,
        focus_history=r.periods,
        metrics=lines,
    )


def _line(
    metric: MetricDef,
    e: MetricEstimate,
    session_rows: Sequence[PlayerMatch],
    priority: dict[str, float],
) -> MetricLine:
    used = [x for x in session_rows if x.values[metric.denominator] > 0]
    n = math.fsum(x.values[metric.denominator] for x in used)
    return MetricLine(
        metric_id=metric.id,
        name=metric.name,
        unit=metric.unit,
        kind=metric.kind,
        direction=metric.direction,
        estimate=e.estimate,
        raw=e.raw,
        session_raw=math.fsum(x.values[metric.numerator] for x in used) / n if n > 0 else None,
        reference_mean=e.reference_mean,
        percentile=e.percentile,
        standing=e.standing,
        is_early=e.is_early,
        priority=priority[metric.id],
    )


def _focus_item(
    con: duckdb.DuckDBPyConnection,
    content: Content,
    period: FocusPeriod,
    line: MetricLine,
    latest: Session,
) -> FocusItem:
    metric = content.metric(period.metric_id)
    return FocusItem(
        metric=line,
        since=period.since,
        week=(latest.end - period.since).days // 7 + 1,
        trend=_trend(period, line, latest),
        start_estimate=period.start_estimate,
        cause=metric.beginner,
        tips=tuple(content.tip(t) for t in metric.tips),
        drills=tuple(content.drill(d) for d in metric.drills),
        evidence_note=metric.evidence_note,
        evidence=load_evidence(con, metric, latest.match_ids, params.N_EVIDENCE_ROUNDS),
        target=line.reference_mean,
    )


def _trend(period: FocusPeriod, line: MetricLine, latest: Session) -> Trend:
    if period.since_session == latest.index:
        return "new"
    if period.start_standing is None or line.standing is None:
        return "flat"
    delta = line.standing - period.start_standing
    if delta >= params.TREND_STANDING_DELTA:
        return "up"
    if delta <= -params.TREND_STANDING_DELTA:
        return "down"
    return "flat"


def _results(con: duckdb.DuckDBPyConnection, match_ids: Sequence[str]) -> tuple[MatchResult, ...]:
    rows = con.execute(
        "SELECT match_id, map_name, match_time, n_rounds_won, n_rounds_lost, mode "
        "FROM fct_player_match WHERE is_user AND list_contains(?, match_id) "
        "ORDER BY match_time, match_id",
        [list(match_ids)],
    ).fetchall()
    return tuple(
        MatchResult(
            match_id=str(r[0]),
            map_name=None if r[1] is None else str(r[1]),
            match_time=cast(dt.datetime, r[2]),
            rounds_won=int(r[3]),
            rounds_lost=int(r[4]),
            mode=str(r[5]),
        )
        for r in rows
    )
