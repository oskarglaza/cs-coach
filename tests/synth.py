"""Synthetic matches written as raw Parquet with the real schema (tests/fixtures/raw_schema.json).

Build a match round by round, add the events a test is about, then `write(data_dir)`. Anything a
test doesn't set is NULL or a plain default, so tests state only what matters to them. SteamIDs
are fake (76561190000000001 upwards); nothing here comes from a real demo.

Players 1-5 start as T (team 2), 6-10 as CT (team 3); they swap sides after `halftime` rounds.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from cs_coach.ingest import raw

SCHEMA: dict[str, dict[str, str]] = json.loads(
    (Path(__file__).parent / "fixtures" / "raw_schema.json").read_text(encoding="utf-8")
)
T, CT = 2, 3
BASE_STEAMID = 76561190000000000
POSITION_EVERY = 16  # 4 Hz at 64 tick, as in extract.py


def sid(i: int) -> int:
    """Fake SteamID64 for player i (1-10)."""
    return BASE_STEAMID + i


@dataclass
class Round:
    num: int
    start_tick: int
    freeze_end_tick: int
    buytime_end_tick: int
    end_tick: int
    winner: str


@dataclass
class _Kill:
    round: Round
    tick: int
    attacker: int | None
    victim: int
    row: dict[str, Any]


@dataclass
class SynthMatch:
    match_id: str = "a" * 64
    tickrate: int = 64
    map_name: str = "de_synth"
    match_time: dt.datetime = dt.datetime(2026, 1, 1, 20, 0, tzinfo=dt.UTC)
    halftime: int | None = None
    n_players: int = 10
    ratings: dict[int, int] = field(default_factory=dict[int, int])  # CS Rating, or skill group
    rank_type: int = 11  # comp_rank_type: 11 Premier, 12 Competitive
    absent: set[tuple[int, int]] = field(default_factory=set[tuple[int, int]])  # (round, player)
    rounds: list[Round] = field(default_factory=list[Round])
    rows: dict[str, list[dict[str, Any]]] = field(
        default_factory=lambda: {t: [] for t in raw.RAW_TABLES}
    )
    kills: list[_Kill] = field(default_factory=list[_Kill])
    inventories: dict[tuple[int, int], list[str]] = field(
        default_factory=dict[tuple[int, int], list[str]]
    )

    # --- structure ------------------------------------------------------------------------

    def team(self, player: int, round_num: int) -> int:
        start = T if player <= self.n_players // 2 else CT
        if self.halftime is not None and round_num > self.halftime:
            return CT if start == T else T
        return start

    def add_round(
        self,
        winner: str = "CT",
        *,
        length_s: float = 60,
        freeze_s: float = 15,
        surrender_at_s: float | None = None,
    ) -> Round:
        """surrender_at_s: the losing side surrenders that long into freeze time, so the round
        ends with no freeze end or buy time end."""
        start = self.rounds[-1].end_tick + 7 * self.tickrate if self.rounds else 100
        freeze = start + int(freeze_s * self.tickrate)
        r = Round(
            num=len(self.rounds) + 1,
            start_tick=start,
            freeze_end_tick=freeze,
            buytime_end_tick=freeze + 20 * self.tickrate,
            end_tick=freeze + int(length_s * self.tickrate),
            winner=winner,
        )
        if surrender_at_s is not None:
            r.freeze_end_tick = r.buytime_end_tick = r.end_tick = start + int(
                surrender_at_s * self.tickrate
            )
        self.rounds.append(r)
        played = r.num - 1
        ev = self.rows["round_events"]
        if r.num == 1:  # the warm-up's last buy time ends just before the match starts
            ev.append(self._event("buytime_ended", start - 1, played, is_warmup_period=True))
            self._economy(r, start - 1, "buytime_end")
            ev.append(self._event("begin_new_match", start + 1, played))
        ev.append(self._event("round_start", start, played, round=float(r.num)))
        if surrender_at_s is None:
            ev.append(self._event("round_freeze_end", freeze, played))
            ev.append(self._event("buytime_ended", r.buytime_end_tick, played))
        reason = "x" if surrender_at_s is None else f"{'ct' if winner == 'T' else 't'}_surrender"
        ev.append(
            self._event(
                "round_end", r.end_tick, r.num, round=float(r.num), winner=winner, reason=reason
            )
        )
        if surrender_at_s is None:
            self._economy(r, freeze, "freeze_end")
            self._economy(r, r.buytime_end_tick, "buytime_end")
        return r

    def tick(self, r: Round, at_s: float) -> int:
        """The tick `at_s` seconds after the round's freeze end."""
        return r.freeze_end_tick + round(at_s * self.tickrate)

    # --- events ---------------------------------------------------------------------------

    def kill(
        self,
        r: Round,
        at_s: float,
        attacker: int | None,
        victim: int,
        *,
        weapon: str = "ak47",
        headshot: bool = False,
        assister: int | None = None,
        flash_assist: bool = False,
    ) -> int:
        """attacker None = the world (bomb, fall damage)."""
        t = self.tick(r, at_s)
        row = {
            **self._common(r, t),
            **self._player("user", victim, r),
            **(self._player("attacker", attacker, r) if attacker else {}),
            **(self._player("assister", assister, r) if assister else {}),
            "weapon": weapon if attacker else "world",
            "headshot": headshot,
            "assistedflash": flash_assist,
            "penetrated": 0,
        }
        self.rows["kills"].append(row)
        self.kills.append(_Kill(r, t, attacker, victim, row))
        return t

    def disconnect(self, r: Round, at_s: float, player: int) -> int:
        """The player leaves the server. CS2 also logs a 'world' self-kill on the same tick."""
        t = self.tick(r, at_s)
        row = {
            **self._common(r, t),
            **self._player("user", player, r),
            **self._player("attacker", player, r),
            "weapon": "world",
            "headshot": False,
            "assistedflash": False,
            "penetrated": 0,
        }
        self.rows["kills"].append(row)
        self.kills.append(_Kill(r, t, player, player, row))
        self.rows["disconnects"].append(
            {**self._common(r, t), "user_steamid": sid(player), "reason": 2}
        )
        return t

    def damage(
        self,
        r: Round,
        at_s: float,
        attacker: int,
        victim: int,
        *,
        dmg_health: int,
        health_after: int,
        weapon: str = "ak47",
    ) -> None:
        self.rows["damages"].append(
            {
                **self._common(r, self.tick(r, at_s)),
                **self._player("user", victim, r),
                **self._player("attacker", attacker, r),
                "weapon": weapon,
                "dmg_health": dmg_health,
                "health": health_after,
            }
        )

    def grenade(self, r: Round, at_s: float, player: int, event: str, entity: int = 1) -> None:
        self.rows["grenades"].append(
            {
                **self._common(r, self.tick(r, at_s)),
                **self._player("user", player, r),
                "event": event,
                "entityid": entity,
            }
        )

    def blind(self, r: Round, at_s: float, flasher: int, victim: int, duration_s: float) -> None:
        self.rows["blinds"].append(
            {
                **self._common(r, self.tick(r, at_s)),
                **self._player("user", victim, r),
                **self._player("attacker", flasher, r),
                "blind_duration": duration_s,
            }
        )

    def shot(self, r: Round, at_s: float, player: int, *, weapon: str, speed: float) -> None:
        self.rows["shots"].append(
            {
                **self._common(r, self.tick(r, at_s)),
                **self._player("user", player, r),
                "weapon": weapon,
                "user_velocity_X": speed,
                "user_velocity_Y": 0.0,
            }
        )

    def holds(self, r: Round, player: int, items: list[str]) -> None:
        """Inventory at every kill in this round (for unused utility at death)."""
        self.inventories[(r.num, player)] = items

    # --- output ---------------------------------------------------------------------------

    def write(self, data_dir: Path) -> None:
        self._derived_tables()
        con = duckdb.connect()
        try:
            for table, columns in SCHEMA.items():
                cols = ", ".join(f'"{c}" {t}' for c, t in columns.items())
                con.execute(f"CREATE TABLE t ({cols})")
                rows = [{"match_id": self.match_id, **row} for row in self.rows[table]]
                if rows:
                    present = [c for c in columns if any(c in r for r in rows)]
                    frame = pd.DataFrame(
                        [[r.get(c) for c in present] for r in rows], columns=present, dtype=object
                    )
                    con.register("frame", frame)
                    con.execute("INSERT INTO t BY NAME SELECT * FROM frame")
                    con.unregister("frame")
                target = raw.table_path(data_dir, table, self.match_id)
                target.parent.mkdir(parents=True, exist_ok=True)
                con.execute(f"COPY t TO '{target.as_posix()}' (FORMAT parquet)")
                con.execute("DROP TABLE t")
        finally:
            con.close()

    def _derived_tables(self) -> None:
        players = range(1, self.n_players + 1)
        self.rows["matches"] = [
            {
                "map_name": self.map_name,
                "match_time": self.match_time,
                "match_time_source": "file_mtime",
                "tickrate": self.tickrate,
                "n_players": self.n_players,
            }
        ]
        self.rows["player_matches"] = [
            {
                "steamid": sid(p),
                "name": f"player{p}",
                "team_num": self.team(p, 1),
                "rank": self.ratings.get(p, 10000),
                "comp_rank_type": self.rank_type,
            }
            for p in players
        ]
        deaths = {(k.round.num, k.victim): k.tick for k in self.kills}
        positions: list[dict[str, Any]] = []
        for r in self.rounds:
            for t in range(r.start_tick, r.end_tick + 1, POSITION_EVERY):
                for p in players:
                    if (r.num, p) in self.absent:
                        continue
                    died = deaths.get((r.num, p))
                    positions.append(
                        {
                            "tick": t,
                            "steamid": sid(p),
                            "team_num": self.team(p, r.num),
                            "is_alive": died is None or t < died,
                            "health": 100,
                            "X": float(p * 100),
                            "Y": 0.0,
                        }
                    )
        self.rows["positions"] = positions
        state: list[dict[str, Any]] = []
        for kill_tick in sorted({k.tick for k in self.kills}):
            r = next(k.round for k in self.kills if k.tick == kill_tick)
            for p in players:
                died = deaths.get((r.num, p))
                state.append(
                    {
                        "tick": kill_tick - 1,
                        "steamid": sid(p),
                        "team_num": self.team(p, r.num),
                        "is_alive": died is None or died >= kill_tick,
                        "health": 100,
                        "current_equip_value": 1000,
                        "inventory": self.inventories.get((r.num, p), ["AK-47"]),
                    }
                )
        self.rows["kill_state"] = state

    def _economy(self, r: Round, tick: int, snapshot: str) -> None:
        for p in range(1, self.n_players + 1):
            self.rows["player_round_economy"].append(
                {
                    "tick": tick,
                    "steamid": sid(p),
                    "team_num": self.team(p, r.num),
                    "balance": 800,
                    "total_rounds_played": r.num - 1,
                    "snapshot": snapshot,
                }
            )

    def _event(self, event: str, tick: int, played: int, **extra: Any) -> dict[str, Any]:
        return {
            "event": event,
            "tick": tick,
            "total_rounds_played": played,
            "is_warmup_period": False,
            **extra,
        }

    def _common(self, r: Round, tick: int) -> dict[str, Any]:
        return {
            "tick": tick,
            "total_rounds_played": r.num - 1,
            "is_warmup_period": False,
            "game_time": tick / self.tickrate,
            "is_bomb_planted": False,
        }

    def _player(self, role: str, player: int | None, r: Round) -> dict[str, Any]:
        if player is None:
            return {}
        return {
            f"{role}_steamid": sid(player),
            f"{role}_name": f"player{player}",
            f"{role}_team_num": self.team(player, r.num),
            f"{role}_X": float(player * 100),
            f"{role}_Y": 0.0,
            f"{role}_Z": 0.0,
        }
