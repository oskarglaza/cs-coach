"""The player profile and the session debrief in the terminal, with Rich (ADR 0031). Written for
gamers: no jargon, no statistics words."""

from __future__ import annotations

import datetime as dt

from rich.console import Console, Group, RenderableType
from rich.padding import Padding
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from cs_coach.coach import params
from cs_coach.coach.evidence import EvidenceRound
from cs_coach.coach.profile import FocusItem, FocusRecord, MatchResult, MetricLine, Profile

TREND = {
    "new": "new this session",
    "up": "[green]improving[/green]",
    "down": "[red]slipping[/red]",
    "flat": "holding steady",
}
METRIC_TREND = {"up": "[green]improving[/green]", "down": "[red]slipping[/red]", "flat": "steady"}
ENDED = {"solved": "[green]solved[/green]", "overtaken": "moved on to something bigger"}


def render_profile(p: Profile, console: Console) -> None:
    """The home view: where you stand, your plan, strengths, every stat and the focus history."""
    console.print(
        Group(
            Text.from_markup("[bold]Your profile[/bold]"),
            _compared(p, sessions=True),
        )
    )
    if p.session:
        console.print(
            f"Last session ({_date(p.session[-1].match_time)}): "
            + " · ".join(_result(m) for m in p.session)
            + "  [dim](cs-coach debrief shows it in detail)[/dim]"
        )
    console.print()
    if p.focus is not None:
        console.print(_focus(p.focus))
    else:
        console.print(_nothing_stands_out())
    if p.up_next:
        console.print()
        console.print(_up_next(p.up_next))
    if p.strengths:
        console.print()
        console.print(_strengths(p.strengths))
    console.print()
    console.print(_all_stats(p.metrics))
    if p.focus_history:
        console.print()
        console.print(_history(p.focus_history))
    console.print(_versions(p))


def render_session(p: Profile, console: Console) -> None:
    """The latest session: results, each stat in it, and the rounds to rewatch."""
    n = len(p.session)
    console.print(
        Group(
            Text.from_markup(
                f"[bold]Your last session[/bold]: {n} match{'es' if n != 1 else ''}"
                + (f" ({' · '.join(_result(m) for m in p.session)})" if p.session else "")
            ),
            _compared(p, sessions=False),
        )
    )
    console.print()
    console.print(_session_stats(p.metrics))
    if p.focus is not None:
        f = p.focus
        parts: list[RenderableType] = [
            Text.from_markup(
                f"[dim]Week {f.week} of this focus (since {_date(f.since)}) · "
                f"{TREND[f.trend]}[/dim]"
            ),
            Text(),
            _you_vs_them(f.metric),
        ]
        parts += _evidence_block(f)
        parts += [Text(), _goal(f)]
        console.print()
        console.print(
            Panel(
                Group(*parts),
                title=f"[bold]Your focus: {f.metric.name}[/bold]",
                title_align="left",
                expand=False,
            )
        )
    else:
        console.print()
        console.print(_nothing_stands_out())
    console.print("\n[dim]Run cs-coach profile for the whole picture and your plan.[/dim]")
    console.print(_versions(p))


def _versions(p: Profile) -> str:
    return (
        f"\n[dim]CS2 Coach {p.code_version} · advice {p.content_version} · "
        f"data v{p.schema_version}[/dim]"
    )


def _nothing_stands_out() -> str:
    return (
        "[green]Nothing stands out right now.[/green] You're at or above players near your "
        "rating on everything I track. Keep playing and I'll tell you when something does."
    )


def value(m: MetricLine, v: float) -> str:
    if m.kind == "rate":
        return f"{v:.0%} {m.unit.removeprefix('% ')}".strip()
    return f"{v:.1f} {m.unit}"


def _number(v: float) -> str:
    return f"{v:,.0f}"


def _compared(d: Profile, *, sessions: bool) -> RenderableType:
    if d.is_user_rated:
        who = f"players around your CS Rating of {_number(d.centre_rating)}"
    else:
        who = (
            f"players around {_number(d.centre_rating)} CS Rating, the middle of your lobbies "
            "(you don't have a rating yet)"
        )
    over = ""
    if sessions:
        over = f" over {d.n_sessions} session{'s' if d.n_sessions != 1 else ''}"
    return Text.from_markup(
        f"[dim]Compared with {who}, from {d.n_matches} of your "
        f"match{'es' if d.n_matches != 1 else ''}{over}.[/dim]"
    )


def _result(m: MatchResult) -> str:
    colour = {"W": "green", "L": "red", "D": "yellow"}[m.result]
    name = (m.map_name or "?").removeprefix("de_").capitalize()
    if m.mode == "competitive":
        name += " (Competitive)"
    return f"{name} [{colour}]{m.result}[/{colour}] {m.rounds_won}-{m.rounds_lost}"


def _focus(f: FocusItem) -> RenderableType:
    m = f.metric
    since = _date(f.since)
    title = f"This week's focus: {m.name}"
    parts: list[RenderableType] = [
        Text.from_markup(
            f"[dim]Week {f.week} of this focus (since {since}) · {TREND[f.trend]}[/dim]"
        ),
        Text(),
        _you_vs_them(m),
        Text(),
        Text.from_markup("[bold]Why it matters[/bold]"),
        Padding(Text(_flow(f.cause)), (0, 0, 0, 2)),
    ]
    if f.tips:
        parts += [Text(), Text.from_markup("[bold]In your next matches[/bold]")]
        for t in f.tips:
            parts += [
                Padding(Text.from_markup(f"• [bold]{t.name}[/bold]"), (0, 0, 0, 2)),
                Padding(Text(_flow(t.text)), (0, 0, 0, 4)),
            ]
    if f.drills:
        parts += [Text(), Text.from_markup("[bold]Practice[/bold]")]
        for d in f.drills:
            where = _lower_first(d.where)
            parts += [
                Padding(
                    Text.from_markup(
                        f"• [bold]{d.name}[/bold] [dim]({d.minutes} min, {where})[/dim]"
                    ),
                    (0, 0, 0, 2),
                ),
                Padding(Text(_flow(d.steps)), (0, 0, 0, 4)),
            ]
    parts += _evidence_block(f)
    parts += [Text(), _goal(f)]
    return Panel(Group(*parts), title=f"[bold]{title}[/bold]", title_align="left", expand=False)


def _evidence_block(f: FocusItem) -> list[RenderableType]:
    if not f.evidence:
        return []
    parts: list[RenderableType] = [
        Text(),
        Text.from_markup(
            f"[bold]Rounds to watch[/bold] [dim]({_lower_first(f.evidence_note)})[/dim]"
        ),
    ]
    parts += [Padding(Text.from_markup(_evidence(e)), (0, 0, 0, 2)) for e in f.evidence]
    return parts


def _goal(f: FocusItem) -> RenderableType:
    m = f.metric
    better = "or better" if m.direction == "higher" else "or lower"
    return Text.from_markup(
        f"[bold]Goal[/bold]: {value(m, f.target)} {better}, like players near your rating. "
        "I'll move you on to something else once you get there."
    )


def _up_next(lines: tuple[MetricLine, ...]) -> RenderableType:
    parts: list[RenderableType] = [
        Text.from_markup("[bold]Up next[/bold] [dim](what I'll pick once your focus is done)[/dim]")
    ]
    for i, m in enumerate(lines, start=1):
        parts.append(
            Padding(
                Text.from_markup(
                    f"{i}. {m.name}: you {value(m, m.estimate)}, players near your rating "
                    f"{value(m, m.reference_mean)}" + _early(m)
                ),
                (0, 0, 0, 2),
            )
        )
    return Group(*parts)


def _strengths(lines: tuple[MetricLine, ...]) -> RenderableType:
    parts: list[RenderableType] = [Text.from_markup("[bold]Keep doing[/bold]")]
    for m in lines:
        ahead = ""
        if m.percentile is not None and m.standing is not None:
            ahead = f" [dim](ahead of {m.standing:.0%} of players near your rating)[/dim]"
        parts.append(
            Padding(
                Text.from_markup(
                    f"[green]✓[/green] {m.name}: {value(m, m.estimate)}{ahead}" + _early(m)
                ),
                (0, 0, 0, 2),
            )
        )
    return Group(*parts)


def _history(records: tuple[FocusRecord, ...]) -> RenderableType:
    parts: list[RenderableType] = [Text.from_markup("[bold]Your focus so far[/bold]")]
    for h in records:
        if h.until is None:
            when, how = f"since {_date(h.since)}", "[bold]now[/bold]"
        else:
            when = f"{_date(h.since)} to {_date(h.until)}"
            how = ENDED[h.ended_because] if h.ended_because else ""
        parts.append(Padding(Text.from_markup(f"• {h.name}, {when}: {how}"), (0, 0, 0, 2)))
    return Group(*parts)


def _early(m: MetricLine) -> str:
    return "  [yellow]early estimate[/yellow]" if m.is_early else ""


def _you_vs_them(m: MetricLine) -> RenderableType:
    t = Table(show_header=False, box=None, pad_edge=False)
    t.add_column(style="bold")
    t.add_column()
    you = value(m, m.estimate)
    if m.session_raw is not None:
        you += f"  [dim](this session: {value(m, m.session_raw)})[/dim]"
    if m.is_early:
        you += "  [yellow]early estimate[/yellow]"
    t.add_row("You", you)
    them = value(m, m.reference_mean)
    if m.percentile is not None and m.standing is not None:
        them += f"  [dim](you're ahead of {m.standing:.0%} of them)[/dim]"
    t.add_row("Players near your rating", them)
    return t


def _evidence(e: EvidenceRound) -> str:
    name = (e.map_name or "?").removeprefix("de_").capitalize()
    mins, secs = divmod(max(round(e.round_time_s), 0), 60)
    side = f" as {e.side}" if e.side else ""
    return (
        f"• {name}, {_date(e.match_time)}, round {e.round_num}{side}, {mins}:{secs:02d} in "
        f"[dim]→ demo_gototick {e.tick}[/dim]"
    )


def _all_stats(lines: tuple[MetricLine, ...]) -> RenderableType:
    t = Table(title="All your stats", title_justify="left", title_style="bold", box=None)
    t.add_column("")
    t.add_column("You", justify="right")
    t.add_column("Near your rating", justify="right")
    t.add_column(f"Last {params.PROFILE_TREND_MATCHES} matches", no_wrap=True)
    t.add_column("", no_wrap=True)
    for m in lines:
        note = "[yellow]early estimate[/yellow]" if m.is_early else ""
        if m.standing is not None and m.percentile is not None:
            note = f"ahead of {m.standing:.0%}" + (f" · {note}" if note else "")
        trend = "[dim]too early to tell[/dim]" if m.trend is None else METRIC_TREND[m.trend]
        t.add_row(m.name, value(m, m.estimate), value(m, m.reference_mean), trend, note)
    return t


def _session_stats(lines: tuple[MetricLine, ...]) -> RenderableType:
    t = Table(title="This session", title_justify="left", title_style="bold", box=None)
    t.add_column("")
    t.add_column("This session", justify="right")
    t.add_column("Your usual", justify="right")
    t.add_column("Near your rating", justify="right")
    for m in lines:
        session = "[dim]-[/dim]" if m.session_raw is None else value(m, m.session_raw)
        t.add_row(m.name, session, value(m, m.estimate), value(m, m.reference_mean))
    return t


def _date(t: dt.datetime) -> str:
    return f"{t.day} {t:%b}"


def _lower_first(text: str) -> str:
    """Lower-case the first letter only, so names like HE and Premier keep their capitals."""
    return text[:1].lower() + text[1:]


def _flow(text: str) -> str:
    return " ".join(text.split())
