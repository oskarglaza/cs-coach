"""The player profile (ADRs 0016, 0031): everything a renderer needs, as one typed,
JSON-serialisable object. The profile is the home view; the latest session is part of it, so the
session view renders from the same object.

`build_profile` reads `coach.duckdb` once, replays the focus history and assembles the result.
The focus follows cause -> tips and drills -> evidence rounds -> success criterion (CLAUDE.md).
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
from cs_coach.coach.estimate import Assessment, MetricEstimate, assess
from cs_coach.coach.evidence import EvidenceRound, load_evidence
from cs_coach.coach.focus import FocusPeriod, Session, replay, rows_up_to
from cs_coach.coach.reference import PlayerMatch, centre_match, load_player_matches, user_rows
from cs_coach.ingest import raw

Trend = Literal["new", "up", "down", "flat"]
MetricTrend = Literal["up", "down", "flat"]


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
    # Standing now against standing before the last PROFILE_TREND_MATCHES matches (ADR 0031);
    # None until there are more matches than that.
    trend: MetricTrend | None = None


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


class FocusRecord(BaseModel):
    """One focus, past or current, as the profile's focus history shows it."""

    model_config = ConfigDict(frozen=True)

    metric_id: str
    name: str
    since: dt.datetime
    until: dt.datetime | None  # end of the session it ended after; None = the current focus
    ended_because: Literal["solved", "overtaken"] | None


class Profile(BaseModel):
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
    up_next: tuple[MetricLine, ...]  # what follows the focus, highest priority first
    strengths: tuple[MetricLine, ...]  # best standing first
    focus_history: tuple[FocusRecord, ...]  # oldest first
    metrics: tuple[MetricLine, ...]  # highest priority first


def build_profile(con: duckdb.DuckDBPyConnection, content: Content) -> Profile | None:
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

    before = earlier_estimates(content, rows)
    lines = tuple(
        _line(content.metric(p.metric_id), estimates[p.metric_id], session_rows, priority, before)
        for p in r.priorities
    )
    focus = None
    if r.focus is not None:
        line = next(x for x in lines if x.metric_id == r.focus.metric_id)
        focus = _focus_item(con, content, r.focus, line, latest)

    up_next, strengths = plan(lines, None if focus is None else focus.metric.metric_id)
    end_of = {s.index: s.end for s in r.sessions}

    centred_on = centre_match(rows)  # the latest Premier match, not a Competitive one (ADR 0029)
    return Profile(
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
        up_next=up_next,
        strengths=strengths,
        focus_history=tuple(
            FocusRecord(
                metric_id=p.metric_id,
                name=content.metric(p.metric_id).name,
                since=p.since,
                until=None if p.until_session is None else end_of[p.until_session],
                ended_because=p.ended_because,
            )
            for p in r.periods
        ),
        metrics=lines,
    )


def plan(
    lines: Sequence[MetricLine], focus_id: str | None
) -> tuple[tuple[MetricLine, ...], tuple[MetricLine, ...]]:
    """Up next (what follows the focus, by priority) and strengths (best standing first)."""
    up_next = tuple(
        x for x in lines if x.metric_id != focus_id and x.priority >= params.MIN_FOCUS_PRIORITY
    )[: params.N_UP_NEXT]
    strengths = sorted(
        (x for x in lines if x.standing is not None and x.standing >= params.STRENGTH_STANDING),
        key=lambda x: (-cast(float, x.standing), x.metric_id),
    )[: params.N_STRENGTHS]
    return up_next, tuple(strengths)


def _line(
    metric: MetricDef,
    e: MetricEstimate,
    session_rows: Sequence[PlayerMatch],
    priority: dict[str, float],
    before: dict[str, MetricEstimate] | None,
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
        trend=None if before is None else _metric_trend(e, before.get(metric.id)),
    )


def earlier_estimates(
    content: Content, rows: Sequence[PlayerMatch]
) -> dict[str, MetricEstimate] | None:
    """The estimates as they stood before the user's last PROFILE_TREND_MATCHES matches, or
    None while the user doesn't have more matches than that (ADR 0031)."""
    mine = user_rows(rows)
    if len(mine) <= params.PROFILE_TREND_MATCHES:
        return None
    then: Assessment | None = assess(
        content, rows_up_to(rows, mine[-params.PROFILE_TREND_MATCHES - 1].match_id)
    )
    return None if then is None else {e.metric_id: e for e in then.estimates}


def _metric_trend(now: MetricEstimate, then: MetricEstimate | None) -> MetricTrend | None:
    if then is None or now.standing is None or then.standing is None:
        return None
    return _direction(now.standing - then.standing)


def _direction(delta: float) -> MetricTrend:
    if delta >= params.TREND_STANDING_DELTA:
        return "up"
    if delta <= -params.TREND_STANDING_DELTA:
        return "down"
    return "flat"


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
    return _direction(line.standing - period.start_standing)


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
