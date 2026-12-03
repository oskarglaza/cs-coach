"""Phase 0 spike: extract one demo into draft raw tables (Parquet) and report size/speed.

Usage: uv run python spikes/extract_spike.py <demo.dem> <out_dir>

Writes <out_dir>/raw/<table>/match_id=<sha256>.parquet and prints one JSON line of
measurements (G2). Tables are a *draft* of the Phase 1 raw schema: column names follow
CLAUDE.md where cheap, but most cleaning is left to SQL, which is where it will live.
Run it under scratch/ only: the output contains other players' SteamIDs and names.
"""

import hashlib
import json
import resource
import sys
import time
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
from demoparser2 import DemoParser

sys.path.insert(0, str(Path(__file__).parent))
from dem_info import match_time

POSITION_EVERY_N_TICKS = 16  # 4 Hz at 64 tick
SNAPSHOT_PROPS = [
    "team_num",
    "health",
    "is_alive",
    "current_equip_value",
    "inventory",
    "has_defuser",
    "armor_value",
]
EVENT_PLAYER_PROPS = ["X", "Y", "Z", "team_num"]
EVENT_OTHER_PROPS = [
    "total_rounds_played",
    "is_warmup_period",
    "is_bomb_planted",
    "game_time",
    "round_start_time",
]
RANK_PROPS = [
    "rank",
    "rank_if_win",
    "rank_if_loss",
    "rank_if_tie",
    "comp_wins",
    "comp_rank_type",
    "team_num",
    "team_name",
]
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


def sha256_file(path: Path) -> tuple[str, float]:
    t0 = time.perf_counter()
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(8 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest(), time.perf_counter() - t0


def event(
    p: DemoParser,
    name: str,
    player: list[str] | None = None,
    other: list[str] | None = None,
) -> pd.DataFrame:
    df = p.parse_event(name, player=player or [], other=other or [])
    return df if isinstance(df, pd.DataFrame) else pd.DataFrame()


def main(demo: Path, out_dir: Path) -> dict[str, Any]:
    m: dict[str, Any] = {"demo": demo.name, "dem_bytes": demo.stat().st_size}
    match_id, m["hash_s"] = sha256_file(demo)
    m["match_id"] = match_id

    t0 = time.perf_counter()
    p = DemoParser(str(demo))
    header = p.parse_header()
    tables: dict[str, pd.DataFrame] = {}
    timings: dict[str, float] = {}

    def timed(name: str, fn: Any) -> None:
        t = time.perf_counter()
        tables[name] = fn()
        timings[name] = round(time.perf_counter() - t, 2)

    info = demo.with_name(demo.name + ".info")
    tables["matches"] = pd.DataFrame(
        [
            {
                "map_name": header.get("map_name"),
                "server_name": header.get("server_name"),
                "patch_version": header.get("patch_version"),
                "match_time": match_time(info) if info.exists() else None,
                "source_file": demo.name,
            }
        ]
    )

    # Round boundaries and game-flow events.
    timed("round_start", lambda: event(p, "round_start"))
    timed(
        "round_freeze_end",
        lambda: event(
            p, "round_freeze_end", other=["total_rounds_played", "is_warmup_period"]
        ),
    )
    timed(
        "round_end",
        lambda: event(
            p, "round_end", other=["is_warmup_period", "total_rounds_played"]
        ),
    )
    timed("round_officially_ended", lambda: event(p, "round_officially_ended"))
    timed("begin_new_match", lambda: event(p, "begin_new_match"))
    timed("rank_update", lambda: event(p, "rank_update"))
    timed("player_disconnect", lambda: event(p, "player_disconnect"))
    timed("player_team", lambda: event(p, "player_team"))

    # Player-match: rank fields at the first freeze end (players are all connected by then).
    def player_matches() -> pd.DataFrame:
        fe = tables["round_freeze_end"]
        first_tick = (
            int(fe["tick"].min())
            if len(fe)
            else int(p.parse_event("begin_new_match")["tick"].min())
        )
        df = p.parse_ticks(RANK_PROPS, ticks=[first_tick])
        names = p.parse_player_info()[["steamid", "name"]]
        df = df.drop(columns=["name"], errors="ignore").merge(
            names, on="steamid", how="outer"
        )
        df["snapshot_tick"] = first_tick
        return df

    timed("player_matches", player_matches)

    # Event tables.
    timed(
        "kills",
        lambda: event(
            p, "player_death", player=EVENT_PLAYER_PROPS, other=EVENT_OTHER_PROPS
        ),
    )
    timed(
        "damages",
        lambda: event(
            p, "player_hurt", player=EVENT_PLAYER_PROPS, other=EVENT_OTHER_PROPS
        ),
    )
    timed(
        "shots",
        lambda: event(
            p,
            "weapon_fire",
            player=[
                *EVENT_PLAYER_PROPS,
                "velocity_X",
                "velocity_Y",
                "velocity_Z",
                "pitch",
                "yaw",
                "is_scoped",
                "active_weapon_name",
            ],
            other=["total_rounds_played", "is_warmup_period"],
        ),
    )
    timed(
        "blinds",
        lambda: event(
            p,
            "player_blind",
            player=["team_num"],
            other=["total_rounds_played", "is_warmup_period"],
        ),
    )

    def grenades() -> pd.DataFrame:
        frames = []
        for name in GRENADE_EVENTS:
            df = event(
                p,
                name,
                player=["team_num"],
                other=["total_rounds_played", "is_warmup_period"],
            )
            if len(df):
                df["event"] = name
                frames.append(df)
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

    timed("grenades", grenades)

    def bomb_events() -> pd.DataFrame:
        frames = []
        for name in BOMB_EVENTS:
            df = event(p, name, other=["total_rounds_played"])
            if len(df):
                df["event"] = name
                frames.append(df)
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

    timed("bomb_events", bomb_events)
    timed(
        "item_pickups",
        lambda: event(
            p,
            "item_pickup",
            player=["team_num", "cash_spent_this_round", "is_freeze_period"],
        ),
    )

    # Round-state snapshots: every player's state one tick before each kill (D13), which
    # also gives the victim's inventory at death.
    def kill_snapshots() -> pd.DataFrame:
        ticks = sorted({int(t) - 1 for t in tables["kills"]["tick"]})
        return p.parse_ticks(SNAPSHOT_PROPS, ticks=ticks)

    timed("kill_snapshots", kill_snapshots)

    # Per-player economy at freeze end and at buy-time end (no purchase event in GOTV demos).
    def economy() -> pd.DataFrame:
        bt = event(p, "buytime_ended")
        ticks = sorted(
            {*map(int, tables["round_freeze_end"]["tick"]), *map(int, bt["tick"])}
        )
        return p.parse_ticks(
            [
                "team_num",
                "balance",
                "cash_spent_this_round",
                "current_equip_value",
                "round_start_equip_value",
                "inventory",
                "total_rounds_played",
            ],
            ticks=ticks,
        )

    timed("economy", economy)

    # Sampled positions.
    def positions() -> pd.DataFrame:
        all_ticks = p.parse_ticks(["is_alive"], ticks=None)["tick"]
        ticks = list(
            range(
                int(all_ticks.min()), int(all_ticks.max()) + 1, POSITION_EVERY_N_TICKS
            )
        )
        return p.parse_ticks(
            ["X", "Y", "Z", "yaw", "pitch", "health", "is_alive", "team_num"],
            ticks=ticks,
        )

    timed("positions", positions)

    m["parse_s"] = round(time.perf_counter() - t0, 2)
    m["table_parse_s"] = timings

    # Write Parquet via DuckDB (D6: no pandas/polars transformations on top).
    t1 = time.perf_counter()
    sizes: dict[str, int] = {}
    rows: dict[str, int] = {}
    con = duckdb.connect()
    try:
        for name, df in tables.items():
            df = df.copy()
            df["match_id"] = match_id
            target = out_dir / "raw" / name / f"match_id={match_id}.parquet"
            target.parent.mkdir(parents=True, exist_ok=True)
            con.register("df", df)
            con.execute(
                f"COPY (SELECT * FROM df) TO '{target.as_posix()}' (FORMAT parquet, COMPRESSION zstd)"
            )
            con.unregister("df")
            sizes[name] = target.stat().st_size
            rows[name] = len(df)
    finally:
        con.close()
    m["write_s"] = round(time.perf_counter() - t1, 2)
    m["parquet_bytes"] = sum(sizes.values())
    m["parquet_bytes_by_table"] = sizes
    m["rows_by_table"] = rows
    m["peak_rss_mb"] = round(
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1
    )
    return m


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]), Path(sys.argv[2])), default=str))
