"""The debrief in the terminal, with Rich. Written for gamers: no jargon, no statistics words."""

from __future__ import annotations

import datetime as dt

from rich.console import Console, Group, RenderableType
from rich.padding import Padding
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from cs_coach.coach.debrief import Debrief, FocusItem, MatchResult, MetricLine
from cs_coach.coach.evidence import EvidenceRound

TREND = {
    "new": "new this session",
    "up": "[green]improving[/green]",
    "down": "[red]slipping[/red]",
    "flat": "holding steady",
}


def render_debrief(d: Debrief, console: Console) -> None:
    console.print(_header(d))
    console.print()
    if d.focus is not None:
        console.print(_focus(d.focus))
    else:
        console.print(
            "[green]Nothing stands out right now.[/green] You're at or above players near your "
            "rating on everything I track. Keep playing and I'll tell you when something does."
        )
    others = [m for m in d.metrics if d.focus is None or m.metric_id != d.focus.metric.metric_id]
    if others:
        console.print()
        console.print(_others(others))
    console.print(
        f"\n[dim]CS2 Coach {d.code_version} · advice {d.content_version} · "
        f"data v{d.schema_version}[/dim]"
    )


def value(m: MetricLine, v: float) -> str:
    if m.kind == "rate":
        return f"{v:.0%} {m.unit.removeprefix('% ')}".strip()
    return f"{v:.1f} {m.unit}"


def _number(v: float) -> str:
    return f"{v:,.0f}"


def _header(d: Debrief) -> RenderableType:
    n = len(d.session)
    lines = [
        Text.from_markup(
            f"[bold]Your debrief[/bold]: {n} match{'es' if n != 1 else ''} this session"
            + (f" ({' · '.join(_result(m) for m in d.session)})" if d.session else "")
        )
    ]
    if d.is_user_rated:
        who = f"players around your CS Rating of {_number(d.centre_rating)}"
    else:
        who = (
            f"players around {_number(d.centre_rating)} CS Rating, the middle of your lobbies "
            "(you don't have a rating yet)"
        )
    lines.append(
        Text.from_markup(
            f"[dim]Compared with {who}, from {d.n_matches} of your "
            f"match{'es' if d.n_matches != 1 else ''}.[/dim]"
        )
    )
    return Group(*lines)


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
    if f.evidence:
        parts += [
            Text(),
            Text.from_markup(
                f"[bold]Rounds to watch[/bold] [dim]({_lower_first(f.evidence_note)})[/dim]"
            ),
        ]
        parts += [Padding(Text.from_markup(_evidence(e)), (0, 0, 0, 2)) for e in f.evidence]
    better = "or better" if m.direction == "higher" else "or lower"
    parts += [
        Text(),
        Text.from_markup(
            f"[bold]Goal[/bold]: {value(m, f.target)} {better}, like players near your rating. "
            "I'll move you on to something else once you get there."
        ),
    ]
    return Panel(Group(*parts), title=f"[bold]{title}[/bold]", title_align="left", expand=False)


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


def _others(lines: list[MetricLine]) -> RenderableType:
    t = Table(title="Everything else", title_justify="left", title_style="bold", box=None)
    t.add_column("")
    t.add_column("You", justify="right")
    t.add_column("Near your rating", justify="right")
    t.add_column("", no_wrap=True)
    for m in lines:
        note = "[yellow]early estimate[/yellow]" if m.is_early else ""
        if m.standing is not None and m.percentile is not None:
            note = f"ahead of {m.standing:.0%}" + (f" · {note}" if note else "")
        t.add_row(m.name, value(m, m.estimate), value(m, m.reference_mean), note)
    return t


def _date(t: dt.datetime) -> str:
    return f"{t.day} {t:%b}"


def _lower_first(text: str) -> str:
    """Lower-case the first letter only, so names like HE and Premier keep their capitals."""
    return text[:1].lower() + text[1:]


def _flow(text: str) -> str:
    return " ".join(text.split())
