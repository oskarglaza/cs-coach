"""Every model, in the order it is built (ADR 0003). A model may only read models above it.

Each model is one `SELECT` in `sql/<layer>/<name>.sql`; the runner wraps it in
`CREATE OR REPLACE VIEW|TABLE`. `stg_*` are views over the raw Parquet; anything read more than
once downstream, or expensive, is a table.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import files
from importlib.resources.abc import Traversable
from typing import Literal

Materialisation = Literal["view", "table"]


@dataclass(frozen=True)
class Model:
    name: str
    materialise: Materialisation

    @property
    def layer(self) -> str:
        return self.name.split("_", 1)[0]

    def sql_file(self) -> Traversable:
        return files("cs_coach.models") / "sql" / self.layer / f"{self.name}.sql"

    def sql(self) -> str:
        return self.sql_file().read_text(encoding="utf-8")


def _view(name: str) -> Model:
    return Model(name, "view")


def _table(name: str) -> Model:
    return Model(name, "table")


MODELS: tuple[Model, ...] = (
    # Staging: parser names → project conventions, one row per source row (ADR 0022).
    _view("stg_weapons"),
    _view("stg_matches"),
    _table("stg_rounds"),
    _view("stg_player_matches"),
    _table("stg_kills"),
    _table("stg_damages"),
    _view("stg_shots"),
    _view("stg_blinds"),
    _view("stg_grenades"),
    _view("stg_bomb_events"),
    _view("stg_kill_state"),
    _view("stg_player_round_economy"),
    _view("stg_positions"),
    _table("stg_player_rounds"),
    # Intermediate: reusable logic.
    _table("int_kills"),
    _table("int_kill_state"),
    # Facts.
    _table("fct_player_round"),
    _table("fct_player_match"),
)
