"""G1: is each player's Premier rating in the demo, and is it the pre-match value?

Usage: uv run python spikes/g1_rating.py <spike_out_dir> <user_steamid64>
Prints only aggregates and the user's own values (no other players' identities).
"""

import sys
from pathlib import Path

import duckdb

raw, user = Path(sys.argv[1]) / "raw", int(sys.argv[2])
con = duckdb.connect()
for t in ["matches", "player_matches", "rank_update", "round_end"]:
    con.execute(
        f"CREATE VIEW {t} AS SELECT * FROM read_parquet('{(raw / t).as_posix()}/*.parquet', union_by_name = true)"
    )

print(
    "Per match: Premier flag, rated players, user's rating, rank field vs rank_update.rank_old"
)
print(
    con.sql(f"""
    WITH pm AS (SELECT match_id, CAST(steamid AS BIGINT) AS steamid, rank, comp_wins, comp_rank_type FROM player_matches),
    ru AS (SELECT match_id, CAST(user_steamid AS BIGINT) AS steamid, rank_old, rank_new, rank_change, num_wins, rank_type_id FROM rank_update)
    SELECT m.map_name, strftime(m.match_time, '%Y-%m-%d %H:%M') AS match_time_utc,
           (SELECT count(*) FROM round_end r WHERE r.match_id = m.match_id) AS n_rounds,
           list_distinct(list(pm.comp_rank_type)) AS rank_types,
           count(*) AS n_players,
           count(*) FILTER (pm.rank > 0) AS n_rated,
           count(*) FILTER (pm.rank = 0) AS n_rank_zero,
           list(pm.comp_wins ORDER BY pm.comp_wins) FILTER (pm.rank = 0) AS wins_of_rank_zero,
           min(pm.rank) FILTER (pm.rank > 0) AS min_rating, max(pm.rank) AS max_rating,
           any_value(pm.rank) FILTER (pm.steamid = {user}) AS user_rank,
           any_value(pm.comp_wins) FILTER (pm.steamid = {user}) AS user_wins,
           any_value(ru.rank_new) FILTER (pm.steamid = {user}) AS user_rank_new,
           count(ru.steamid) AS n_rank_update,
           count(*) FILTER (ru.rank_old = pm.rank) AS n_rank_eq_rank_old
    FROM matches m JOIN pm USING (match_id) LEFT JOIN ru USING (match_id, steamid)
    GROUP BY ALL ORDER BY match_time_utc
""")
    .fetchdf()
    .to_string()
)

print(
    "\nrank_update rows that disagree with the rank field (old value), or with rank_type 11:"
)
print(
    con.sql("""
    SELECT pm.rank AS rank_field, ru.rank_old, ru.rank_new, ru.rank_change, ru.num_wins, ru.rank_type_id
    FROM rank_update ru JOIN player_matches pm
      ON pm.match_id = ru.match_id AND CAST(pm.steamid AS BIGINT) = CAST(ru.user_steamid AS BIGINT)
    WHERE pm.rank <> ru.rank_old OR ru.rank_type_id <> 11
""")
    .fetchdf()
    .to_string()
)
print("\nrank = 0 vs comp_wins (is 0 = 'fewer than 10 wins / hidden'?):")
print(
    con.sql(
        """SELECT rank = 0 AS is_rank_zero, min(comp_wins), max(comp_wins), count(*) FROM player_matches GROUP BY 1"""
    )
    .fetchdf()
    .to_string()
)
