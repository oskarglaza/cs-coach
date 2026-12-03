from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import pytest

from cs_coach.ingest.raw import RAW_TABLES


@dataclass
class FakeExtraction:
    tables: dict[str, pd.DataFrame]
    is_premier: bool = True
    rank_type: int | None = 11
    has_info_file: bool = False
    notes: list[str] = field(default_factory=list[str])


def fake_tables(n_rows: int = 2) -> dict[str, pd.DataFrame]:
    """Tiny synthetic raw tables: every table has a tick and an anonymised SteamID."""
    base = pd.DataFrame(
        {
            "tick": pd.array(range(n_rows), dtype="Int64"),
            "steamid": pd.array([76561190000000000 + i for i in range(n_rows)], dtype="Int64"),
        }
    )
    return {name: base.copy() for name in RAW_TABLES}


def premier(_: Path) -> FakeExtraction:
    return FakeExtraction(fake_tables())


@pytest.fixture
def demo_dir(tmp_path: Path) -> Path:
    """A folder with three fake demos (their content only needs to be distinct bytes)."""
    d = tmp_path / "replays"
    d.mkdir()
    for i in range(3):
        (d / f"match{i}.dem").write_bytes(f"PBDEMS2 fake demo {i}".encode() * 100)
    (d / "notes.txt").write_text("not a demo", encoding="utf-8")
    return d
