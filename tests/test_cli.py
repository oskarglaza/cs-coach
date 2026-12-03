from __future__ import annotations

import functools
from pathlib import Path

import pytest
from typer.testing import CliRunner

from cs_coach import cli, steam
from cs_coach.config import CONFIG_ENV_VAR, Config, load_config, save_config
from cs_coach.ingest import pipeline
from tests.conftest import premier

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
    return config_path


def test_default_command_ingests(env: Path) -> None:
    result = runner.invoke(cli.app, [])
    assert result.exit_code == 0, result.output
    assert "Found 3 demo(s): 3 new." in result.output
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
