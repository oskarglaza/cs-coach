"""The `cs-coach` command (D17). Messages are written for gamers, not engineers."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import duckdb
import typer
from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn, TimeElapsedColumn
from rich.table import Table

from cs_coach import __version__, steam, watch
from cs_coach.coach.content import load_content
from cs_coach.coach.profile import Profile, build_profile
from cs_coach.config import (
    Config,
    ConfigError,
    default_config_path,
    load_config,
    save_config,
    set_value,
)
from cs_coach.ingest.files import DemoFile, discover_demos
from cs_coach.ingest.manifest import Manifest, Status
from cs_coach.ingest.pipeline import IngestReport, ingest
from cs_coach.ingest.raw import RAW_DIR
from cs_coach.models.runner import NothingToBuild, db_path, rebuild
from cs_coach.render.terminal import render_profile, render_session

app = typer.Typer(
    name="cs-coach",
    help="CS2 Coach: learns from your own CS2 demos and tells you what to work on next.",
    no_args_is_help=False,
    add_completion=False,
    rich_markup_mode=None,
)
config_app = typer.Typer(help="Show or change your settings.", no_args_is_help=False)
app.add_typer(config_app, name="config")

console = Console(highlight=False)
err = Console(stderr=True, highlight=False)


# --- Shared helpers ------------------------------------------------------------------------


@dataclass(frozen=True)
class DemoSource:
    path: Path
    origin: str  # "CS2 replays folder" or "your settings"


def demo_sources(config: Config, detection: steam.SteamDetection) -> list[DemoSource]:
    out: list[DemoSource] = []
    if config.auto_detect_replays:
        out += [DemoSource(p, "CS2 replays folder") for p in detection.replays_folders]
    out += [DemoSource(p, "your settings") for p in config.demo_folders]
    return out


@contextmanager
def friendly_errors() -> Iterator[None]:
    try:
        yield
    except ConfigError as e:
        err.print(f"[red]Problem with your settings:[/red] {e}")
        raise typer.Exit(1) from e


def _load() -> Config:
    with friendly_errors():
        return load_config()


def _size(path: Path) -> int:
    if not path.exists():
        return 0
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def _human(n: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


# --- Commands ----------------------------------------------------------------------------


def _version(value: bool) -> None:
    if value:
        console.print(f"CS2 Coach {__version__}")
        raise typer.Exit


@app.callback(invoke_without_command=True)
def main_callback(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option("--version", callback=_version, is_eager=True, help="Show the version."),
    ] = False,
) -> None:
    """With no command: read any new demos, work out your stats and show your profile."""
    if ctx.invoked_subcommand is None:
        _ingest_rebuild_show(profile_command)


def _ingest_rebuild_show(show: Callable[[], None]) -> None:
    ingest_command()
    if rebuild_command():
        console.print()
        show()


def user_steamid(config: Config, detection: steam.SteamDetection) -> int | None:
    if config.steamid:
        return config.steamid
    return detection.account.steamid if detection.account else None


@app.command("rebuild")
def rebuild_command() -> bool:
    """Work out your stats again from the demos already read. Safe to run any time."""
    config = _load()
    data_dir = config.resolved_data_dir()
    with console.status("Working out stats..."):
        try:
            report = rebuild(data_dir, user_steamid=user_steamid(config, steam.detect()))
        except NothingToBuild:
            console.print("No demos read yet, so there are no stats to work out.")
            return False
        except Exception as e:
            err.print(
                "[red]Your demos were read, but working out the stats failed.[/red] "
                "This is a bug in CS2 Coach, not something you did. Your demos and data are "
                f"safe. Please report it with this message:\n  {e}"
            )
            raise typer.Exit(1) from e
    console.print(f"Stats updated from {report.n_matches} match(es).")
    return True


@app.command("profile")
def profile_command() -> None:
    """Show your player profile: where you stand, your plan and how you're trending."""
    _show(render_profile)


@app.command("debrief")
def debrief_command() -> None:
    """Show how your last session went and which rounds to rewatch."""
    _show(render_session)


def _show(render: Callable[[Profile, Console], None]) -> None:
    """Build the profile from the demos already read and render it."""
    config = _load()
    detection = steam.detect()
    steamid = user_steamid(config, detection)
    if steamid is None:
        err.print(
            "[yellow]I don't know which player is you.[/yellow] Set your SteamID with:\n"
            "  cs-coach config set steamid <your 17-digit SteamID64>\n"
            "(cs-coach doctor shows what I could find.)"
        )
        raise typer.Exit(1)

    path = db_path(config.resolved_data_dir())
    if not path.exists():
        console.print("No stats yet. Run cs-coach to read your demos first.")
        return
    if _built_for(path) != steamid and not rebuild_command():
        return

    con = duckdb.connect(path, read_only=True)
    try:
        profile = build_profile(con, load_content())
    finally:
        con.close()

    if profile is None:
        console.print(
            "I couldn't find you in any of your demos yet, or none of your lobbies had a rated "
            "player to compare you with. Play a Premier match, download it in CS2 "
            "(Watch → Your Matches) and run cs-coach again."
        )
        return
    render(profile, console)
    if not config.steamid and detection.account:
        a = detection.account
        console.print(
            f"[dim]Coaching the Steam account {a.persona_name or a.account_name}. Not you? "
            "Run cs-coach config set steamid <your SteamID64>.[/dim]"
        )


def _built_for(path: Path) -> int | None:
    """The SteamID the stats were last worked out for."""
    con = duckdb.connect(path, read_only=True)
    try:
        rows = con.execute("SELECT user_steamid FROM coach_settings").fetchall()
    finally:
        con.close()
    return int(rows[0][0]) if rows and rows[0][0] is not None else None


def _sources_or_exit(config: Config) -> list[DemoSource]:
    sources = demo_sources(config, steam.detect())
    if not sources:
        err.print(
            "[yellow]I couldn't find any folders with demos.[/yellow]\n"
            "CS2 keeps downloaded demos in its replays folder, and I couldn't find Steam on this "
            "computer. Tell me where your demos are with:\n"
            '  cs-coach config add-folder "C:\\path\\to\\your\\demos"'
        )
        raise typer.Exit(1)
    return sources


@app.command("ingest")
def ingest_command() -> IngestReport:
    """Read new demos from your CS2 replays folder and any folders in your settings."""
    config = _load()
    sources = _sources_or_exit(config)
    data_dir = config.resolved_data_dir()
    with Progress(
        TextColumn("Reading demos"),
        BarColumn(),
        MofNCompleteColumn(),
        TextColumn("{task.description}"),
        TimeElapsedColumn(),
        console=console,
        transient=True,
    ) as bar:
        task = bar.add_task("", total=None)

        def on_demo(demo: DemoFile, i: int, n: int) -> None:
            bar.update(task, total=n, completed=i - 1, description=demo.path.name)

        report = ingest(
            [s.path for s in sources],
            data_dir,
            archive=config.archive_demos,
            archive_dir=config.resolved_archive_dir(),
            progress=on_demo,
        )
    _print_report(report)
    return report


# Swapped in tests so the watch loop runs without waiting.
_clock = time.monotonic
_sleep = time.sleep


@app.command("watch")
def watch_command() -> None:
    """Keep running and show your debrief whenever you download new demos. Ctrl+C stops it."""
    config = _load()
    folders = [s.path for s in _sources_or_exit(config)]
    _ingest_rebuild_show(debrief_command)  # catch up on anything downloaded since the last run
    watcher = watch.Watcher.from_demos(discover_demos(folders))
    console.print(
        "\n[bold]Watching for new demos.[/bold] Download your matches in CS2 "
        "(Watch → Your Matches) and your debrief will show here once the downloads finish. "
        "Leave this window open; press Ctrl+C to stop."
    )
    try:
        while True:
            _sleep(watch.POLL_S)
            demos = discover_demos(folders)
            action = watcher.step(demos, _clock())
            if action is watch.Action.INGEST:
                console.print()
                report = ingest_command()
                watcher.ingested(demos, _clock(), anything_new=report.count(Status.INGESTED) > 0)
            elif action is watch.Action.DEBRIEF and rebuild_command():
                console.print()
                debrief_command()
                console.print("\n[dim]Still watching. Press Ctrl+C to stop.[/dim]")
    except KeyboardInterrupt:
        console.print("\nStopped watching.")


def _print_report(report: IngestReport) -> None:
    new = report.count(Status.INGESTED)
    skipped = report.count(Status.SKIPPED)
    failed = report.count(Status.FAILED)
    unchanged = report.count("unchanged")
    if report.found == 0:
        console.print(
            "No demos found yet. In CS2, open Watch → Your Matches and download a match, "
            "then run this again."
        )
        return
    parts = [f"{new} new" if new else "no new demos"]
    if unchanged:
        parts.append(f"{unchanged} already read")
    if skipped:
        parts.append(f"{skipped} skipped")
    if failed:
        parts.append(f"{failed} couldn't be read")
    console.print(f"Found {report.found} demo(s): " + ", ".join(parts) + ".")
    for o in report.outcomes:
        if o.status == Status.SKIPPED:
            console.print(f"  [dim]Skipped[/dim] {o.demo.path.name}: {o.reason}")
        elif o.status == Status.FAILED:
            console.print(f"  [red]Couldn't read[/red] {o.demo.path.name}: {o.reason}")
        elif o.status == Status.INGESTED and o.reason:
            console.print(f"  [yellow]Note[/yellow] {o.demo.path.name}: {o.reason}")


@app.command("doctor")
def doctor_command() -> None:
    """Show what CS2 Coach found on this computer, and anything that needs fixing."""
    problems: list[str] = []
    config_path = default_config_path()
    try:
        config = load_config(config_path)
    except ConfigError as e:
        problems.append(str(e))
        config = Config()
    detection = steam.detect()

    t = Table(show_header=False, box=None, pad_edge=False)
    t.add_column(style="bold")
    t.add_column()
    t.add_row("Version", __version__)
    t.add_row(
        "Settings file", f"{config_path}" + ("" if config_path.exists() else " (not created yet)")
    )

    _doctor_folders(t, problems, config, detection)
    _doctor_steamid(t, problems, config, detection)

    data_dir = config.resolved_data_dir()
    t.add_row("Data folder", str(data_dir))
    counts = Manifest.load(data_dir).counts()
    t.add_row(
        "Demos read",
        f"{counts['ingested']} read, {counts['skipped']} skipped, "
        f"{counts['failed']} couldn't be read",
    )
    archive_dir = config.resolved_archive_dir()
    if config.archive_demos:
        t.add_row("Demo backups", str(archive_dir))
    archive_note = "" if config.archive_demos else " (backups are turned off)"
    t.add_row(
        "Disk used",
        f"{_human(_size(data_dir / RAW_DIR) + _size(db_path(data_dir)))} data, "
        f"{_human(_size(archive_dir))} demo backups{archive_note}",
    )
    console.print(t)

    if problems:
        console.print()
        for p in problems:
            console.print(f"[yellow]•[/yellow] {p}")
        raise typer.Exit(1)
    console.print("\n[green]Everything looks fine.[/green]")


def _doctor_folders(
    t: Table, problems: list[str], config: Config, detection: steam.SteamDetection
) -> None:
    if detection.steam_root:
        t.add_row("Steam", str(detection.steam_root))
    else:
        t.add_row("Steam", "not found")
        if not config.demo_folders:
            problems.append(
                "I couldn't find Steam. If it's installed somewhere unusual, add your demos "
                'folder with: cs-coach config add-folder "<folder>"'
            )

    sources = demo_sources(config, detection)
    if config.auto_detect_replays and detection.steam_root and not detection.replays_folders:
        problems.append(
            "Steam is installed but I couldn't find CS2's replays folder. Download a match in "
            "CS2 (Watch → Your Matches) or add your demos folder with cs-coach config add-folder."
        )
    for s in sources:
        if s.path.is_dir():
            n = len(discover_demos([s.path]))
            t.add_row("Demos", f"{s.path} ({n} demo{'s' if n != 1 else ''}, from {s.origin})")
        else:
            t.add_row("Demos", f"{s.path} (missing, from {s.origin})")
            problems.append(f"The folder {s.path} in your settings doesn't exist.")
    if not sources:
        t.add_row("Demos", "no folders")


def _doctor_steamid(
    t: Table, problems: list[str], config: Config, detection: steam.SteamDetection
) -> None:
    if config.steamid:
        t.add_row("Your SteamID", f"{config.steamid} (from your settings)")
    elif detection.account:
        a = detection.account
        t.add_row("Your SteamID", f"{a.steamid} ({a.persona_name or a.account_name}, from Steam)")
    elif len(detection.accounts) > 1:
        t.add_row("Your SteamID", "several Steam accounts on this computer")
        problems.append(
            "Several Steam accounts have signed in here, so I can't tell which is yours. "
            "Set it with: cs-coach config set steamid <your 17-digit SteamID64>"
        )
    else:
        t.add_row("Your SteamID", "not found")
        problems.append(
            "I couldn't work out your SteamID. Set it with: "
            "cs-coach config set steamid <your 17-digit SteamID64>"
        )


# --- Config ---------------------------------------------------------------------------------


@config_app.callback(invoke_without_command=True)
def config_show(ctx: typer.Context) -> None:
    """Show your settings."""
    if ctx.invoked_subcommand is not None:
        return
    config = _load()
    console.print(f"Settings file: {default_config_path()}\n")
    for name, info in Config.model_fields.items():
        value = getattr(config, name)
        shown = (
            "(empty)"
            if value in (None, [])
            else ", ".join(str(v) for v in value)  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
            if isinstance(value, list)
            else str(value).lower()
            if isinstance(value, bool)
            else str(value)
        )
        console.print(f"[bold]{name}[/bold] = {shown}")
        if info.description:
            console.print(f"  [dim]{info.description}[/dim]")


@config_app.command("set")
def config_set(
    key: Annotated[str, typer.Argument(help="The setting to change, e.g. archive_demos.")],
    value: Annotated[str, typer.Argument(help='The new value. Use "" to go back to the default.')],
) -> None:
    """Change a setting."""
    with friendly_errors():
        config = set_value(load_config(), key, value)
        path = save_config(config)
    console.print(f"Saved {key} in {path}.")


@config_app.command("add-folder")
def config_add_folder(
    folder: Annotated[Path, typer.Argument(help="A folder with .dem files in it.")],
) -> None:
    """Add a folder to look for demos in."""
    with friendly_errors():
        config = load_config()
        folder = folder.expanduser()
        if not folder.is_dir():
            err.print(f"[red]There's no folder at {folder}.[/red] Check the path and try again.")
            raise typer.Exit(1)
        folder = folder.resolve()
        if folder in config.demo_folders:
            console.print(f"{folder} is already in your settings.")
            return
        config = config.model_copy(update={"demo_folders": [*config.demo_folders, folder]})
        save_config(Config.model_validate(config.model_dump()))
    n = len(discover_demos([folder]))
    console.print(f"Added {folder} ({n} demo{'s' if n != 1 else ''} there).")


@config_app.command("remove-folder")
def config_remove_folder(
    folder: Annotated[Path, typer.Argument(help="A folder previously added.")],
) -> None:
    """Stop looking for demos in a folder. The demos themselves are left alone."""
    with friendly_errors():
        config = load_config()
        keep = [f for f in config.demo_folders if f not in {folder, folder.expanduser().resolve()}]
        if len(keep) == len(config.demo_folders):
            err.print(f"{folder} isn't in your settings.")
            raise typer.Exit(1)
        save_config(config.model_copy(update={"demo_folders": keep}))
    console.print(f"Removed {folder}.")


def main() -> None:
    app()
