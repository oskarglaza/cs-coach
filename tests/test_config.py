from pathlib import Path

import pytest

from cs_coach import config as cfg


def test_missing_file_gives_defaults(tmp_path: Path) -> None:
    c = cfg.load_config(tmp_path / "config.toml")
    assert c == cfg.Config()
    assert c.archive_demos is True
    assert c.resolved_data_dir() == cfg.default_data_dir()


def test_archive_dir_defaults_inside_data_dir(tmp_path: Path) -> None:
    c = cfg.Config(data_dir=tmp_path / "data")
    assert c.resolved_archive_dir() == tmp_path / "data" / cfg.ARCHIVE_DIR
    c = cfg.set_value(c, "archive_dir", str(tmp_path / "hdd"))
    assert c.resolved_archive_dir() == tmp_path / "hdd"
    assert cfg.set_value(c, "archive_dir", "").archive_dir is None


def test_round_trip_only_writes_changes(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "config.toml"
    c = cfg.Config(
        steamid=76561198000000002,
        demo_folders=[Path("G:/CS replays"), tmp_path / "it's here"],
        archive_demos=False,
    )
    cfg.save_config(c, path)
    text = path.read_text(encoding="utf-8")
    assert "auto_detect_replays" not in text
    assert cfg.load_config(path) == c


def test_round_trip_survives_awkward_paths(tmp_path: Path) -> None:
    # Backslashes, both quote marks, a tab and a carriage return must all come back intact.
    awkward = [r"C:\Users\me\CS replays", 'say "hi"', "it's", "tab\there", "cr\rhere"]
    c = cfg.Config(demo_folders=[Path(s) for s in awkward])
    path = tmp_path / "config.toml"
    cfg.save_config(c, path)
    assert cfg.load_config(path) == c


def test_env_var_overrides_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cfg.CONFIG_ENV_VAR, str(tmp_path / "x.toml"))
    assert cfg.default_config_path() == tmp_path / "x.toml"


@pytest.mark.parametrize(
    ("content", "fragment"),
    [
        ("steamid = ", "couldn't be read"),
        ("stemid = 1", "stemid"),
        ("steamid = 123", "SteamID64"),
    ],
)
def test_bad_files_explain_themselves(tmp_path: Path, content: str, fragment: str) -> None:
    path = tmp_path / "config.toml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(cfg.ConfigError, match=fragment):
        cfg.load_config(path)


def test_set_value() -> None:
    c = cfg.set_value(cfg.Config(), "archive_demos", "no")
    assert c.archive_demos is False
    c = cfg.set_value(c, "archive_demos", "")
    assert c.archive_demos is True
    c = cfg.set_value(c, "steamid", " 76561198000000002 ")
    assert c.steamid == 76561198000000002
    c = cfg.set_value(c, "demo_folders", "D:/demos")
    assert c.demo_folders == [Path("D:/demos")]


@pytest.mark.parametrize(
    ("key", "value", "fragment"),
    [
        ("nope", "1", "no setting"),
        ("archive_demos", "maybe", "true or false"),
        ("steamid", "abc", "Can't set"),
    ],
)
def test_set_value_errors(key: str, value: str, fragment: str) -> None:
    with pytest.raises(cfg.ConfigError, match=fragment):
        cfg.set_value(cfg.Config(), key, value)
