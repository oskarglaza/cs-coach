"""User configuration: a small TOML file in the platform's config folder (D17).

Every setting has a sensible default so a gamer can start without touching it. The file is
only written when the user changes something with `cs-coach config set`.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

import platformdirs
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

APP_NAME = "cs-coach"
CONFIG_ENV_VAR = "CS_COACH_CONFIG"
ARCHIVE_DIR = "demos"  # default backup folder inside the data folder


class ConfigError(Exception):
    """The config file exists but can't be used. The message is written for gamers."""


class Config(BaseModel):
    """Settings, with defaults. Unknown keys are rejected so typos don't pass silently."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    steamid: int | None = Field(
        default=None,
        description="Your SteamID64. Leave empty to detect it from Steam.",
    )
    demo_folders: list[Path] = Field(
        default_factory=list,
        description="Extra folders to look for demos in, as well as CS2's own replays folder.",
    )
    auto_detect_replays: bool = Field(
        default=True,
        description="Look for demos in CS2's replays folder automatically.",
    )
    archive_demos: bool = Field(
        default=True,
        description="Keep a compressed copy of each demo, so it survives Valve deleting it.",
    )
    data_dir: Path | None = Field(
        default=None,
        description="Where CS2 Coach keeps its data. Leave empty for the default.",
    )
    archive_dir: Path | None = Field(
        default=None,
        description=(
            "Where to keep the demo backups (they get big: about 140 MB a match). Leave empty "
            "to keep them in the data folder. Changing it doesn't move backups already made."
        ),
    )

    @field_validator("steamid")
    @classmethod
    def _steamid_is_64_bit(cls, v: int | None) -> int | None:
        # SteamID64s for individual accounts start at 76561197960265728.
        if v is not None and not (76561197960265728 <= v < 2**64):
            raise ValueError("that doesn't look like a SteamID64 (a 17-digit number)")
        return v

    def resolved_data_dir(self) -> Path:
        return self.data_dir if self.data_dir is not None else default_data_dir()

    def resolved_archive_dir(self) -> Path:
        if self.archive_dir is not None:
            return self.archive_dir
        return self.resolved_data_dir() / ARCHIVE_DIR


def default_config_path() -> Path:
    override = os.environ.get(CONFIG_ENV_VAR)
    if override:
        return Path(override)
    return Path(platformdirs.user_config_dir(APP_NAME, appauthor=False)) / "config.toml"


def default_data_dir() -> Path:
    return Path(platformdirs.user_data_dir(APP_NAME, appauthor=False))


def load_config(path: Path | None = None) -> Config:
    path = path or default_config_path()
    if not path.exists():
        return Config()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise ConfigError(
            f"Your settings file at {path} couldn't be read ({e}). "
            "Fix it in a text editor, or delete it to go back to the defaults."
        ) from e
    try:
        return Config.model_validate(data)
    except ValidationError as e:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or 'file'}: {err['msg']}" for err in e.errors()
        )
        raise ConfigError(
            f"Your settings file at {path} has a problem: {problems}. "
            "Fix it in a text editor, or delete it to go back to the defaults."
        ) from e


def save_config(config: Config, path: Path | None = None) -> Path:
    """Write only the settings that differ from the defaults, atomically."""
    path = path or default_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    defaults = Config()
    lines = ["# CS2 Coach settings. Edit with `cs-coach config set` or a text editor.", ""]
    for name in Config.model_fields:
        value = getattr(config, name)
        if value != getattr(defaults, name):
            lines.append(f"{name} = {_toml_value(value)}")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Path):
        return _toml_string(str(value))
    if isinstance(value, str):
        return _toml_string(value)
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"  # pyright: ignore[reportUnknownVariableType]
    raise TypeError(f"can't write {type(value).__name__} to TOML")


def _toml_string(s: str) -> str:
    # Literal strings keep Windows backslashes readable; fall back to escaping if needed.
    if "'" not in s and "\n" not in s:
        return f"'{s}'"
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def set_value(config: Config, key: str, raw: str) -> Config:
    """Return a copy of `config` with `key` set from the user's text `raw`.

    Lists (demo_folders) are replaced by a single folder; use `add_demo_folder` to append.
    An empty string resets the key to its default.
    """
    if key not in Config.model_fields:
        known = ", ".join(Config.model_fields)
        raise ConfigError(f"There's no setting called '{key}'. The settings are: {known}.")
    data = config.model_dump()
    if raw == "":
        data[key] = Config.model_fields[key].get_default(call_default_factory=True)
    elif key == "demo_folders":
        data[key] = [raw]
    elif Config.model_fields[key].annotation is bool:
        lowered = raw.strip().lower()
        if lowered not in {"true", "false", "yes", "no", "on", "off", "1", "0"}:
            raise ConfigError(f"'{key}' must be true or false.")
        data[key] = lowered in {"true", "yes", "on", "1"}
    else:
        data[key] = raw.strip()
    try:
        return Config.model_validate(data)
    except ValidationError as e:
        raise ConfigError(f"Can't set '{key}' to '{raw}': {e.errors()[0]['msg']}.") from e
