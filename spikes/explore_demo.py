"""Phase 0 exploration: dump header, game events, player info and rank fields for one demo.

Usage: uv run python spikes/explore_demo.py <path-to-.dem>
Prints to stdout; run with output redirected into scratch/ if you want to keep it.
"""

import sys
import time
from pathlib import Path

from demoparser2 import DemoParser

path = Path(sys.argv[1])
t0 = time.perf_counter()
p = DemoParser(str(path))
print("header:", p.parse_header())
events = p.list_game_events()
print("game events:", sorted(events))
print("player_info:\n", p.parse_player_info())
rank_fields = [
    "rank",
    "rank_if_win",
    "rank_if_loss",
    "rank_if_tie",
    "comp_wins",
    "comp_rank_type",
    "team_num",
    "team_name",
]
ticks = p.parse_ticks(rank_fields, ticks=None)
print("rank fields, first and last tick per player:")
first = ticks.sort_values("tick").groupby("steamid").first()
last = ticks.sort_values("tick").groupby("steamid").last()
print(first.join(last, rsuffix="_last").to_string())
print("distinct (rank, comp_rank_type) per player across demo:")
print(ticks.groupby("steamid")[["rank", "comp_rank_type"]].nunique().to_string())
print(f"elapsed {time.perf_counter() - t0:.1f}s")
