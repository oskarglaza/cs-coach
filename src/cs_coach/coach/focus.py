"""Sessions and the sticky weekly focus, derived by replaying the user's history (ADR 0014).

Nothing here is stored: the focus history is recomputed from the matches every time, session by
session in chronological order, so `rebuild` can never lose it and the same demos always give
the same history. Time comes from match timestamps, never the clock.

Rules (ADR 0026), checked at the end of each session:
- No focus yet: take the top priority, if it is worth anything (MIN_FOCUS_PRIORITY).
- Solved: the focus metric's standing reaches FOCUS_SOLVED_STANDING. Switch at once.
- Overtaken: the focus has been held FOCUS_MIN_DAYS and another metric's priority is at least
  FOCUS_OVERTAKE_RATIO times the focus's. Switch.
- Otherwise keep it.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from cs_coach.coach import params
from cs_coach.coach.content import Content
from cs_coach.coach.estimate import Assessment, MetricEstimate, assess
from cs_coach.coach.priority import Priority, prioritise
from cs_coach.coach.reference import PlayerMatch, user_rows


class Session(BaseModel):
    model_config = ConfigDict(frozen=True)

    index: int  # 1-based, chronological
    match_ids: tuple[str, ...]
    start: dt.datetime
    end: dt.datetime  # time of the last match


class FocusPeriod(BaseModel):
    model_config = ConfigDict(frozen=True)

    metric_id: str
    since: dt.datetime  # end of the session it was chosen after
    since_session: int
    start_estimate: float
    start_standing: float | None
    until_session: int | None = None  # None = still the focus
    ended_because: Literal["solved", "overtaken"] | None = None


class Replay(BaseModel):
    model_config = ConfigDict(frozen=True)

    sessions: tuple[Session, ...]
    periods: tuple[FocusPeriod, ...]
    assessment: Assessment | None  # after the latest session
    priorities: tuple[Priority, ...]

    @property
    def focus(self) -> FocusPeriod | None:
        last = self.periods[-1] if self.periods else None
        return last if last is not None and last.until_session is None else None


def split_sessions(rows: Sequence[PlayerMatch]) -> tuple[Session, ...]:
    """The user's matches grouped into sessions: a gap over SESSION_GAP_HOURS starts a new one."""
    gap = dt.timedelta(hours=params.SESSION_GAP_HOURS)
    groups: list[list[PlayerMatch]] = []
    for r in user_rows(rows):
        if groups and r.match_time - groups[-1][-1].match_time <= gap:
            groups[-1].append(r)
        else:
            groups.append([r])
    return tuple(
        Session(
            index=i,
            match_ids=tuple(r.match_id for r in g),
            start=g[0].match_time,
            end=g[-1].match_time,
        )
        for i, g in enumerate(groups, start=1)
    )


def rows_up_to(rows: Sequence[PlayerMatch], match_id: str) -> list[PlayerMatch]:
    """The rows of that match and every match before it."""
    key = next(r.order_key for r in rows if r.match_id == match_id)
    return [r for r in rows if r.order_key <= key]


def replay(content: Content, rows: Sequence[PlayerMatch]) -> Replay:
    sessions = split_sessions(rows)
    periods: list[FocusPeriod] = []
    assessment: Assessment | None = None
    priorities: tuple[Priority, ...] = ()

    for s in sessions:
        a = assess(content, rows_up_to(rows, s.match_ids[-1]))
        if a is None:
            continue
        assessment, priorities = a, prioritise(content, a)
        estimates = {e.metric_id: e for e in a.estimates}
        top = priorities[0] if priorities else None
        if top is not None and top.priority < params.MIN_FOCUS_PRIORITY:
            top = None

        current = periods[-1] if periods and periods[-1].until_session is None else None
        if current is not None:
            ended = _ending(current, s, estimates, priorities)
            if ended is not None:
                periods[-1] = current.model_copy(
                    update={"until_session": s.index, "ended_because": ended}
                )
                current = None
                if top is not None and top.metric_id == periods[-1].metric_id:
                    top = None  # a focus just solved isn't picked again straight away
        if current is None and top is not None:
            e = estimates[top.metric_id]
            periods.append(
                FocusPeriod(
                    metric_id=top.metric_id,
                    since=s.end,
                    since_session=s.index,
                    start_estimate=e.estimate,
                    start_standing=e.standing,
                )
            )

    return Replay(
        sessions=sessions,
        periods=tuple(periods),
        assessment=assessment,
        priorities=priorities,
    )


def _ending(
    focus: FocusPeriod,
    session: Session,
    estimates: dict[str, MetricEstimate],
    priorities: Sequence[Priority],
) -> Literal["solved", "overtaken"] | None:
    e = estimates.get(focus.metric_id)
    if e is None:
        return None
    if e.standing is not None and e.standing >= params.FOCUS_SOLVED_STANDING:
        return "solved"
    held = session.end - focus.since
    if held < dt.timedelta(days=params.FOCUS_MIN_DAYS):
        return None
    mine = next((p.priority for p in priorities if p.metric_id == focus.metric_id), 0.0)
    top = priorities[0]
    if (
        top.metric_id != focus.metric_id
        and top.priority >= params.MIN_FOCUS_PRIORITY
        and top.priority >= params.FOCUS_OVERTAKE_RATIO * mine
    ):
        return "overtaken"
    return None
