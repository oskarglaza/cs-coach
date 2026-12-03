from __future__ import annotations

import functools
from pathlib import Path

import pytest
from typer.testing import CliRunner

from cs_coach import cli, steam
from cs_coach.config import CONFIG_ENV_VAR, Config, load_config, save_config
from cs_coach.ingest import pipeline
from cs_coach.models.runner import RebuildReport, rebuild
from tests.conftest import premier
from tests.synth import SynthMatch

runner = CliRunner()


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, demo_dir: Path) -> Path:
    """Isolated settings and data folders, a fake Steam with the demo folder as replays."""
    config_path = tmp_path / "settings" / "config.toml"
    monkeypatch.setenv(CONFIG_ENV_VAR, str(config_path))
    monkeypatch.setenv("COLUMNS", "400")  # long temporary paths would otherwise wrap
    save_config(Config(data_dir=tmp_path / "data"), config_path)
    detection = steam.SteamDetection(
        steam_root=tmp_path / "Steam",
        replays_folders=[demo_dir],
        account=steam.SteamAccount(76561190000000001, "acct", "Player", most_recent=True),
    )
    monkeypatch.setattr(cli.steam, "detect", lambda: detection)
    monkeypatch.setattr(
        cli,
        "ingest",
        functools.partial(pipeline.ingest, extractor=premier, parser=("fake", "1")),
    )
    # The fake demos' tables can't be modelled; rebuilds are tested on synthetic matches.
    monkeypatch.setattr(cli, "rebuild", _no_rebuild)
    return config_path


def _no_rebuild(data_dir: Path, *, user_steamid: int | None) -> RebuildReport:
    return RebuildReport(data_dir / "coach.duckdb", 3, ())


def test_default_command_ingests_then_rebuilds(env: Path) -> None:
    result = runner.invoke(cli.app, [])
    assert result.exit_code == 0, result.output
    assert "Found 3 demo(s): 3 new." in result.output
    assert "Stats updated from 3 match(es)." in result.output
    again = runner.invoke(cli.app, ["ingest"])
    assert "no new demos, 3 already read" in again.output


def test_ingest_without_any_folder_explains_what_to_do(
    env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli.steam, "detect", steam.SteamDetection)
    result = runner.invoke(cli.app, ["ingest"])
    assert result.exit_code == 1
    assert "config add-folder" in result.output


def test_doctor_all_fine(env: Path) -> None:
    result = runner.invoke(cli.app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "3 demos" in result.output
    assert "76561190000000001" in result.output
    assert "Everything looks fine" in result.output


def test_doctor_reports_problems(
    env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(cli.steam, "detect", steam.SteamDetection)
    save_config(Config(data_dir=tmp_path / "data", demo_folders=[tmp_path / "gone"]), env)
    result = runner.invoke(cli.app, ["doctor"])
    assert result.exit_code == 1
    assert "doesn't exist" in result.output
    assert "SteamID" in result.output


def test_doctor_survives_a_broken_settings_file(env: Path) -> None:
    env.write_text("this is = = not toml", encoding="utf-8")
    result = runner.invoke(cli.app, ["doctor"])
    assert result.exit_code == 1
    assert "couldn't be read" in result.output


def test_config_set_show_and_folders(env: Path, tmp_path: Path) -> None:
    assert runner.invoke(cli.app, ["config", "set", "archive_demos", "off"]).exit_code == 0
    assert load_config(env).archive_demos is False

    bad = runner.invoke(cli.app, ["config", "set", "steamid", "123"])
    assert bad.exit_code == 1
    assert "SteamID64" in bad.output

    folder = tmp_path / "more demos"
    folder.mkdir()
    assert runner.invoke(cli.app, ["config", "add-folder", str(folder)]).exit_code == 0
    assert runner.invoke(cli.app, ["config", "add-folder", str(folder)]).exit_code == 0
    assert load_config(env).demo_folders == [folder.resolve()]
    assert runner.invoke(cli.app, ["config", "add-folder", str(tmp_path / "nope")]).exit_code == 1

    shown = runner.invoke(cli.app, ["config"])
    assert "archive_demos = false" in shown.output
    assert str(folder.resolve()) in shown.output

    assert runner.invoke(cli.app, ["config", "remove-folder", str(folder)]).exit_code == 0
    assert load_config(env).demo_folders == []


def test_version() -> None:
    result = runner.invoke(cli.app, ["--version"])
    assert result.exit_code == 0
    assert "CS2 Coach" in result.output


def test_rebuild_builds_the_database(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "rebuild", rebuild)
    data = load_config(env).resolved_data_dir()
    empty = runner.invoke(cli.app, ["rebuild"])
    assert empty.exit_code == 0, empty.output
    assert "No demos read yet" in empty.output

    m = SynthMatch()
    m.add_round()
    m.write(data)
    result = runner.invoke(cli.app, ["rebuild"])
    assert result.exit_code == 0, result.output
    assert "Stats updated from 1 match(es)." in result.output
    assert (data / "coach.duckdb").exists()


def test_rebuild_failure_is_explained(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(data_dir: Path, *, user_steamid: int | None) -> RebuildReport:
        raise RuntimeError("model fct_x failed: boom")

    monkeypatch.setattr(cli, "rebuild", broken)
    result = runner.invoke(cli.app, ["rebuild"])
    assert result.exit_code == 1
    assert "not something you did" in result.output
    assert "model fct_x failed: boom" in result.output


def test_watch_shows_a_debrief_after_a_new_demo_arrives(
    env: Path, demo_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shown: list[float] = []
    clock = [0.0]
    monkeypatch.setattr(cli, "debrief_command", lambda: shown.append(clock[0]))
    monkeypatch.setattr(cli, "_clock", lambda: clock[0])

    def sleep(seconds: float) -> None:
        clock[0] += seconds
        if clock[0] == 20:  # a match is downloaded while watching
            (demo_dir / "new.dem").write_bytes(b"PBDEMS2 new demo" * 100)
        if clock[0] > 300:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli, "_sleep", sleep)
    result = runner.invoke(cli.app, ["watch"])
    assert result.exit_code == 0, result.output
    assert "Found 3 demo(s): 3 new." in result.output  # catching up first
    assert "Watching" in result.output
    assert "Found 4 demo(s): 1 new, 3 already read." in result.output
    assert "Stopped watching." in result.output
    # Once on start, once after the new demo has settled and things have gone quiet.
    assert len(shown) == 2
    assert 20 + cli.watch.SETTLE_S + cli.watch.QUIET_S <= shown[1] <= 300
