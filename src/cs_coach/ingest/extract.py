"""The parser adapter (D5): the only module that imports demoparser2.

`extract(demo)` turns one `.dem` into the raw tables of the data contract, as pandas frames
(demoparser2's native output). Cleaning, typing and naming beyond the minimum happen in SQL
(`models/sql/stg`), so the raw layer stays close to what the parser emits.

Spike 0001 showed each parser call is a full pass over the file, so this makes exactly one
`parse_events` call and one `parse_ticks` call, then splits the results into tables.
"""

from __future__ import annotations

import datetime as dt
import importlib.metadata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from demoparser2 import DemoParser  # pyright: ignore[reportMissingTypeStubs]

from cs_coach.ingest.dem_info import info_path, match_time

PARSER_NAME = "demoparser2"
PREMIER_RANK_TYPE = 11  # comp_rank_type for Premier (spike 0001, G1)
POSITION_EVERY_N_TICKS = 16  # 4 Hz at 64 tick

ROLES = ("user", "attacker", "assister")

# Player properties requested for events, and which event tables keep which of them.
EVENT_PLAYER_PROPS = [
    "X",
    "Y",
    "Z",
    "team_num",
    "velocity_X",
    "velocity_Y",
    "velocity_Z",
    "pitch",
    "yaw",
    "is_scoped",
    "active_weapon_name",
]
EVENT_OTHER_PROPS = [
    "total_rounds_played",
    "is_warmup_period",
    "is_bomb_planted",
    "game_time",
    "round_start_time",
]
_XYZ_TEAM = ["X", "Y", "Z", "team_num"]

ROUND_EVENTS = ["begin_new_match", "round_start", "round_freeze_end", "buytime_ended", "round_end"]
GRENADE_EVENTS = [
    "hegrenade_detonate",
    "flashbang_detonate",
    "smokegrenade_detonate",
    "inferno_startburn",
    "decoy_started",
]
BOMB_EVENTS = [
    "bomb_beginplant",
    "bomb_planted",
    "bomb_begindefuse",
    "bomb_defused",
    "bomb_exploded",
    "bomb_dropped",
    "bomb_pickup",
]

# raw table -> (events it's built from, player props it keeps)
EVENT_TABLES: dict[str, tuple[list[str], list[str]]] = {
    "round_events": (ROUND_EVENTS, []),
    "kills": (["player_death"], _XYZ_TEAM),
    "damages": (["player_hurt"], _XYZ_TEAM),
    "shots": (["weapon_fire"], EVENT_PLAYER_PROPS),
    "blinds": (["player_blind"], ["team_num"]),
    "grenades": (GRENADE_EVENTS, _XYZ_TEAM),
    "bomb_events": (BOMB_EVENTS, _XYZ_TEAM),
    "disconnects": (["player_disconnect"], []),
}
ALL_EVENTS = sorted({e for events, _ in EVENT_TABLES.values() for e in events} | {"rank_update"})

# Tick snapshots: raw table -> props.
RANK_PROPS = [
    "team_num",
    "team_name",
    "rank",
    "comp_rank_type",
    "comp_wins",
    "rank_if_win",
    "rank_if_loss",
    "rank_if_tie",
]
STATE_PROPS = [
    "team_num",
    "is_alive",
    "health",
    "armor_value",
    "has_helmet",
    "has_defuser",
    "current_equip_value",
    "inventory",
]
ECONOMY_PROPS = [
    "team_num",
    "balance",
    "cash_spent_this_round",
    "current_equip_value",
    "round_start_equip_value",
    "inventory",
    "total_rounds_played",
]
POSITION_PROPS = ["team_num", "X", "Y", "Z", "yaw", "pitch", "health", "is_alive"]
ALL_TICK_PROPS = sorted({*RANK_PROPS, *STATE_PROPS, *ECONOMY_PROPS, *POSITION_PROPS})


# Columns that must be integers in every file, even when a value is missing (pandas would
# otherwise turn them into floats in demos where a player disconnects). Role-prefixed event
# columns (user_/attacker_/assister_) match on the part after the prefix.
INT_COLUMNS = {
    "tick",
    "snapshot_tick",
    "team_num",
    "health",
    "armor_value",
    "current_equip_value",
    "round_start_equip_value",
    "balance",
    "cash_spent_this_round",
    "total_rounds_played",
    "rank",
    "comp_rank_type",
    "comp_wins",
    "rank_if_win",
    "rank_if_loss",
    "rank_if_tie",
    "rank_old",
    "rank_new",
    "rank_change",
    "rank_type_id",
    "num_wins",
}
STEAMID_COLUMNS = {"steamid", "xuid"}


class ExtractError(Exception):
    """The demo couldn't be read. The message is shown to the user."""


@dataclass
class Extraction:
    tables: dict[str, pd.DataFrame]
    is_premier: bool
    rank_type: int | None
    has_info_file: bool
    notes: list[str] = field(default_factory=list[str])


def parser_version() -> str:
    try:
        return importlib.metadata.version(PARSER_NAME)
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def extract(demo: Path) -> Extraction:
    """Parse one demo into raw tables (without `match_id`, which the writer adds)."""
    try:
        parser = DemoParser(str(demo))
        header: dict[str, str] = parser.parse_header()
        events = _parse_events(parser)
        player_info: pd.DataFrame = parser.parse_player_info()
    except Exception as e:  # demoparser2 raises plain Exceptions for corrupt files
        raise ExtractError(f"the demo file couldn't be read ({e})") from e

    rounds = events["round_events"]
    freeze_ends = _ticks(rounds, "round_freeze_end")
    buytime_ends = _ticks(rounds, "buytime_ended")
    round_ends = _ticks(rounds, "round_end")
    if not freeze_ends or not round_ends:
        raise ExtractError("the demo has no complete rounds (it may be cut short or corrupt)")

    first_tick = min(freeze_ends)
    kill_state_ticks = sorted({int(t) - 1 for t in events["kills"]["tick"]})
    start = min(_ticks(rounds, "begin_new_match") or _ticks(rounds, "round_start") or [first_tick])
    position_ticks = list(range(start, max(round_ends) + 1, POSITION_EVERY_N_TICKS))
    all_ticks = sorted(
        {first_tick, *kill_state_ticks, *freeze_ends, *buytime_ends, *position_ticks}
    )
    try:
        ticks: pd.DataFrame = parser.parse_ticks(ALL_TICK_PROPS, ticks=all_ticks)
    except Exception as e:
        raise ExtractError(f"the demo file couldn't be read ({e})") from e

    player_matches = _player_matches(ticks, first_tick, player_info, events["rank_update"])
    rank_type = _mode(player_matches["comp_rank_type"])
    if rank_type is None:  # e.g. every player disconnected before the first freeze end
        rank_type = _mode(player_matches["rank_type_id"])
    has_info = info_path(demo).exists()

    tables: dict[str, pd.DataFrame] = {
        "matches": _matches(demo, header, rounds, has_info, len(player_matches)),
        "player_matches": player_matches,
        **{name: events[name] for name in EVENT_TABLES},
        "kill_state": _at(ticks, kill_state_ticks, STATE_PROPS),
        "player_round_economy": pd.concat(
            [
                _at(ticks, freeze_ends, ECONOMY_PROPS).assign(snapshot="freeze_end"),
                _at(ticks, buytime_ends, ECONOMY_PROPS).assign(snapshot="buytime_end"),
            ],
            ignore_index=True,
        ),
        "positions": _at(ticks, position_ticks, POSITION_PROPS),
    }
    return Extraction(
        tables={name: _normalise(df) for name, df in tables.items()},
        is_premier=rank_type == PREMIER_RANK_TYPE,
        rank_type=rank_type,
        has_info_file=has_info,
    )


def _parse_events(parser: DemoParser) -> dict[str, pd.DataFrame]:
    raw: list[tuple[str, pd.DataFrame]] = parser.parse_events(
        ALL_EVENTS, player=EVENT_PLAYER_PROPS, other=EVENT_OTHER_PROPS
    )
    by_event = {name: df for name, df in raw}
    out: dict[str, pd.DataFrame] = {"rank_update": _drop_player_props(by_event, "rank_update", [])}
    for table, (event_names, keep) in EVENT_TABLES.items():
        frames = [
            _drop_player_props(by_event, e, keep).assign(event=e)
            for e in event_names
            if e in by_event and len(by_event[e])
        ]
        out[table] = (
            pd.concat(frames, ignore_index=True)
            if frames
            else pd.DataFrame({"tick": pd.Series(dtype="int64"), "event": pd.Series(dtype=str)})
        )
        if len(event_names) == 1:
            out[table] = out[table].drop(columns="event")
    return out


def _drop_player_props(
    by_event: dict[str, pd.DataFrame], name: str, keep: list[str]
) -> pd.DataFrame:
    df = by_event.get(name, pd.DataFrame({"tick": pd.Series(dtype="int64")}))
    drop = [
        f"{role}_{prop}"
        for role in ROLES
        for prop in EVENT_PLAYER_PROPS
        if prop not in keep and f"{role}_{prop}" in df.columns
    ]
    return df.drop(columns=drop)


def _ticks(rounds: pd.DataFrame, event: str) -> list[int]:
    if "event" not in rounds.columns:
        return []
    return sorted({int(t) for t in rounds.loc[rounds["event"] == event, "tick"]})


def _at(ticks: pd.DataFrame, wanted: list[int], props: list[str]) -> pd.DataFrame:
    cols = ["tick", "steamid", "name", *props]
    return ticks.loc[ticks["tick"].isin(wanted), cols].reset_index(drop=True)


def _player_matches(
    ticks: pd.DataFrame, first_tick: int, player_info: pd.DataFrame, rank_update: pd.DataFrame
) -> pd.DataFrame:
    """One row per player: rating fields at the first freeze end, plus the match-end update.

    `rank` at the first freeze end is the pre-match rating (G1); it reads 0 after a player
    disconnects, which is why it isn't taken later.
    """
    snap = _at(ticks, [first_tick], RANK_PROPS).rename(columns={"tick": "snapshot_tick"})  # pyright: ignore[reportCallIssue]
    info = player_info[["steamid", "name"]].rename(columns={"name": "info_name"})  # pyright: ignore[reportCallIssue]
    df = snap.merge(info, on="steamid", how="outer")
    df["name"] = df["name"].fillna(df["info_name"])
    df = df.drop(columns="info_name")
    if len(rank_update):
        upd = rank_update[
            ["user_steamid", "rank_old", "rank_new", "rank_change", "rank_type_id", "num_wins"]
        ].rename(columns={"user_steamid": "steamid"})  # pyright: ignore[reportCallIssue]
        upd["steamid"] = upd["steamid"].astype(df["steamid"].dtype)
        df = df.merge(upd, on="steamid", how="left")
    else:
        for col in ("rank_old", "rank_new", "rank_change", "rank_type_id", "num_wins"):
            df[col] = pd.Series(dtype="Int64")
    return df.sort_values("steamid", kind="stable").reset_index(drop=True)


def _matches(
    demo: Path, header: dict[str, str], rounds: pd.DataFrame, has_info: bool, n_players: int
) -> pd.DataFrame:
    when = match_time(info_path(demo)) if has_info else None
    source = "info_file"
    if when is None:
        when = dt.datetime.fromtimestamp(demo.stat().st_mtime, dt.UTC)
        source = "file_mtime"
    return pd.DataFrame(
        [
            {
                "map_name": header.get("map_name"),
                "server_name": header.get("server_name"),
                "patch_version": header.get("patch_version"),
                "demo_version_guid": header.get("demo_version_guid"),
                "match_time": when,
                "match_time_source": source,
                "tickrate": _tickrate(rounds),
                "n_players": n_players,
            }
        ]
    )


def _tickrate(rounds: pd.DataFrame) -> int | None:
    """Ticks per second, from the first and last round events' tick and game_time."""
    if "game_time" not in rounds.columns or len(rounds) < 2:
        return None
    r = rounds.dropna(subset=["game_time"]).sort_values("tick")
    if len(r) < 2:
        return None
    dt_s = float(r["game_time"].iloc[-1]) - float(r["game_time"].iloc[0])
    dticks = int(r["tick"].iloc[-1]) - int(r["tick"].iloc[0])
    return round(dticks / dt_s) if dt_s > 0 else None


def _mode(values: Iterable[object]) -> int | None:
    """Most common non-zero value; ties go to the smallest, so the result is deterministic."""
    counts = Counter(v for v in map(_as_int, values) if v)
    if not counts:
        return None
    top = max(counts.values())
    return min(v for v, n in counts.items() if n == top)


def _as_int(v: object) -> int | None:
    if isinstance(v, str):
        return int(v) if v.strip().isdigit() else None
    try:
        return int(v)  # pyright: ignore[reportArgumentType]
    except (TypeError, ValueError, OverflowError):  # None, NaN, pd.NA
        return None


def _base_name(col: str) -> str:
    for role in ROLES:
        if col.startswith(role + "_"):
            return col[len(role) + 1 :]
    return col


def _normalise(df: pd.DataFrame) -> pd.DataFrame:
    """Give columns the same type in every demo: nullable 64-bit integers for counts, ticks,
    ratings and SteamIDs (SteamID64 fits in a signed BIGINT, D7)."""
    df = df.copy()
    for col in df.columns:
        base = _base_name(str(col))
        if base in STEAMID_COLUMNS:
            # Element by element: going through float64 would corrupt 17-digit SteamIDs.
            df[col] = pd.array([_as_int(v) for v in df[col]], dtype="Int64")
        elif base in INT_COLUMNS:
            numeric = pd.Series(pd.to_numeric(df[col], errors="coerce"), index=df.index)
            df[col] = numeric.round().astype("Int64")
    return df
