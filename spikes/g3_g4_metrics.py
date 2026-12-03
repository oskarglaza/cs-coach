"""G3 (metric feasibility) and G4 ("when do I die untraded?") over the spike's Parquet.

Usage: uv run python spikes/g3_g4_metrics.py <spike_out_dir> <user_steamid64> [trade_window_s, default 4]

The SQL here is a rough draft of the stg/int/fct models. Output goes to stdout and to
<spike_out_dir>/g3_user_per_match.csv (the user's own per-match stats, for checking
against Leetify / CS Demo Manager). Only the user's values and lobby aggregates are printed.
"""

import sys
from pathlib import Path

import duckdb

out, user = Path(sys.argv[1]), int(sys.argv[2])
raw = out / "raw"
TRADE_WINDOW_S = (
    float(sys.argv[3]) if len(sys.argv) > 3 else 4.0
)  # 4 s matches Leetify KAST on all 7 checked matches (5 s did not)
MOVING_SPEED = (
    80  # units/s; rifles lose accuracy at roughly a third of their max speed (~215-250)
)
RIFLES = "('weapon_ak47','weapon_m4a1','weapon_m4a1_silencer','weapon_galilar','weapon_famas','weapon_aug','weapon_sg556')"
GRENADE_NAMES = "['Smoke Grenade','Flashbang','High Explosive Grenade','Molotov','Incendiary Grenade','Decoy Grenade']"

con = duckdb.connect()
for t in [p.name for p in raw.iterdir()]:
    con.execute(
        f"CREATE VIEW raw_{t} AS SELECT * FROM read_parquet('{(raw / t).as_posix()}/*.parquet', union_by_name = true)"
    )


def q(sql: str) -> None:
    con.execute(sql)


def show(title: str, sql: str) -> None:
    print(f"\n## {title}")
    print(con.sql(sql).fetchdf().to_string(index=False))


# --- staging -------------------------------------------------------------------------
q("""CREATE VIEW stg_matches AS
SELECT match_id, map_name, match_time,
       -- ticks per second from the engine clock, not assumed
       (SELECT round(regr_slope(tick, game_time)) FROM raw_kills k WHERE k.match_id = m.match_id) AS tickrate
FROM raw_matches m""")
q("""CREATE TABLE stg_rounds AS
SELECT s.match_id, s.round AS round_num, s.tick AS start_tick,
       f.tick AS freeze_end_tick, e.tick AS end_tick, e.winner AS winner_side, e.reason,
       coalesce(lead(s.tick) OVER (PARTITION BY s.match_id ORDER BY s.round), 2147483647) AS next_start_tick
FROM raw_round_start s
LEFT JOIN raw_round_end e ON e.match_id = s.match_id AND e.round = s.round
LEFT JOIN raw_round_freeze_end f ON f.match_id = s.match_id AND f.total_rounds_played + 1 = s.round""")
q("""CREATE MACRO side(n) AS CASE n WHEN 2 THEN 'T' WHEN 3 THEN 'CT' END""")
q("""CREATE TABLE stg_kills AS
SELECT k.match_id, r.round_num, k.tick, k.tick > r.end_tick AS is_after_round_end,
       TRY_CAST(k.attacker_steamid AS BIGINT) AS attacker_steamid, TRY_CAST(k.user_steamid AS BIGINT) AS victim_steamid,
       TRY_CAST(k.assister_steamid AS BIGINT) AS assister_steamid, side(k.assister_team_num) AS assister_side, k.assistedflash AS is_flash_assist,
       side(k.attacker_team_num) AS attacker_side, side(k.user_team_num) AS victim_side,
       k.weapon, k.headshot AS is_headshot, k.user_X AS victim_x, k.user_Y AS victim_y, k.is_bomb_planted,
       k.attacker_steamid IS NULL OR k.attacker_steamid = k.user_steamid AS is_world_or_self,
       k.attacker_team_num = k.user_team_num AND k.attacker_steamid <> k.user_steamid AS is_teamkill
FROM raw_kills k ASOF JOIN stg_rounds r ON k.match_id = r.match_id AND k.tick >= r.start_tick""")
q("""CREATE TABLE stg_damages AS
SELECT d.match_id, r.round_num, d.tick, TRY_CAST(d.attacker_steamid AS BIGINT) AS attacker_steamid,
       TRY_CAST(d.user_steamid AS BIGINT) AS victim_steamid, d.weapon, d.dmg_health,
       -- dmg_health is uncapped (up to 500); real damage is the drop in health
       coalesce(lag(d.health) OVER (PARTITION BY d.match_id, r.round_num, d.user_steamid ORDER BY d.tick), 100) - d.health AS dmg_health_capped,
       d.attacker_team_num <> d.user_team_num AND d.attacker_steamid IS NOT NULL AS is_enemy_damage
FROM raw_damages d ASOF JOIN stg_rounds r ON d.match_id = r.match_id AND d.tick >= r.start_tick""")
q("""CREATE TABLE stg_positions AS
SELECT p.match_id, r.round_num, p.tick, CAST(p.steamid AS BIGINT) AS steamid, side(p.team_num) AS side, p.is_alive, p.X AS x, p.Y AS y
FROM raw_positions p ASOF JOIN stg_rounds r ON p.match_id = r.match_id AND p.tick >= r.start_tick
WHERE p.tick BETWEEN r.freeze_end_tick AND r.end_tick""")
q("""CREATE TABLE stg_player_rounds AS  -- who was on the server, on which side, each round
SELECT match_id, round_num, steamid, any_value(side) AS side, count(*) AS n_samples
FROM stg_positions WHERE side IS NOT NULL GROUP BY ALL""")

# --- intermediate --------------------------------------------------------------------
q(f"""CREATE TABLE int_kills AS
WITH k AS (SELECT * FROM stg_kills WHERE NOT is_world_or_self AND NOT is_teamkill),
w AS (SELECT k.*, m.tickrate * {TRADE_WINDOW_S} AS window_ticks FROM k JOIN stg_matches m USING (match_id))
SELECT w.*,
  row_number() OVER (PARTITION BY match_id, round_num ORDER BY tick) = 1 AS is_opening,
  EXISTS (SELECT 1 FROM k k2 WHERE k2.match_id = w.match_id AND k2.victim_steamid = w.attacker_steamid
          AND k2.attacker_side = w.victim_side AND k2.tick > w.tick AND k2.tick <= w.tick + w.window_ticks) AS is_traded_death,
  EXISTS (SELECT 1 FROM k k0 WHERE k0.match_id = w.match_id AND k0.attacker_steamid = w.victim_steamid
          AND k0.victim_side = w.attacker_side AND k0.tick < w.tick AND k0.tick >= w.tick - w.window_ticks) AS is_trade_kill
FROM w""")
q(f"""CREATE TABLE int_death_state AS  -- D13 snapshot at tick - 1
SELECT k.match_id, k.tick, k.victim_steamid,
  count(*) FILTER (s.is_alive AND side(s.team_num) = k.victim_side) AS alive_own,
  count(*) FILTER (s.is_alive AND side(s.team_num) = k.attacker_side) AS alive_enemy,
  any_value(len(list_intersect(s.inventory, {GRENADE_NAMES}))) FILTER (CAST(s.steamid AS BIGINT) = k.victim_steamid) AS n_grenades_held
FROM int_kills k JOIN raw_kill_snapshots s ON s.match_id = k.match_id AND s.tick = k.tick - 1
GROUP BY ALL""")

# --- fact: player-match metrics -------------------------------------------------------
q(f"""CREATE TABLE fct_player_match AS
WITH pr AS (SELECT match_id, steamid, count(*) AS n_rounds FROM stg_player_rounds GROUP BY ALL),
base AS (SELECT pr.*, pm.rank FROM raw_player_matches pm JOIN pr ON pr.match_id = pm.match_id AND pr.steamid = CAST(pm.steamid AS BIGINT)),
kast AS (
  SELECT r.match_id, r.steamid, count(*) FILTER (
     EXISTS (SELECT 1 FROM int_kills k WHERE k.match_id = r.match_id AND k.round_num = r.round_num AND (k.attacker_steamid = r.steamid OR (k.assister_steamid = r.steamid AND k.assister_side <> k.victim_side)))
     OR NOT EXISTS (SELECT 1 FROM stg_kills k WHERE k.match_id = r.match_id AND k.round_num = r.round_num AND k.victim_steamid = r.steamid AND NOT k.is_after_round_end)
     OR EXISTS (SELECT 1 FROM int_kills k WHERE k.match_id = r.match_id AND k.round_num = r.round_num AND k.victim_steamid = r.steamid AND k.is_traded_death)
  ) AS n_kast_rounds
  FROM stg_player_rounds r GROUP BY ALL),
kills AS (SELECT match_id, attacker_steamid AS steamid, count(*) AS n_kills, count(*) FILTER (is_headshot) AS n_hs_kills,
            count(*) FILTER (is_trade_kill) AS n_trade_kills,
            count(*) FILTER (is_opening) AS n_opening_wins FROM int_kills GROUP BY ALL),
deaths AS (SELECT k.match_id, k.victim_steamid AS steamid, count(*) AS n_deaths, count(*) FILTER (is_traded_death) AS n_traded_deaths,
            count(*) FILTER (is_opening) AS n_opening_losses,
            count(*) FILTER (s.alive_own > s.alive_enemy) AS n_deaths_at_advantage,
            count(*) FILTER (s.n_grenades_held > 0) AS n_deaths_with_utility
           FROM int_kills k LEFT JOIN int_death_state s USING (match_id, tick, victim_steamid) GROUP BY ALL),
teammate_deaths AS (  -- opportunities to trade: a teammate of p died to an enemy while p was alive
  SELECT r.match_id, r.steamid, count(*) AS n_teammate_deaths
  FROM int_kills k JOIN stg_player_rounds r ON r.match_id = k.match_id AND r.round_num = k.round_num AND r.side = k.victim_side AND r.steamid <> k.victim_steamid
  GROUP BY ALL),
assists AS (SELECT match_id, assister_steamid AS steamid, count(*) AS n_assists, count(*) FILTER (is_flash_assist) AS n_flash_assists
            FROM int_kills WHERE assister_steamid IS NOT NULL AND assister_side <> victim_side GROUP BY ALL),
all_deaths AS (  -- scoreboard deaths: includes bomb, fall, world and self kills
  SELECT match_id, victim_steamid AS steamid, count(*) AS n_deaths_all FROM stg_kills GROUP BY ALL),
dmg AS (SELECT match_id, attacker_steamid AS steamid, sum(dmg_health_capped) AS damage,
          sum(dmg_health_capped) FILTER (weapon IN ('hegrenade','inferno','molotov','incgrenade')) AS utility_damage
        FROM stg_damages WHERE is_enemy_damage GROUP BY ALL),
util AS (SELECT match_id, CAST(user_steamid AS BIGINT) AS steamid, count(*) AS n_utility,
           count(*) FILTER (event = 'flashbang_detonate') AS n_flashes, count(*) FILTER (event = 'smokegrenade_detonate') AS n_smokes,
           count(*) FILTER (event = 'hegrenade_detonate') AS n_he, count(*) FILTER (event = 'inferno_startburn') AS n_fires
         FROM raw_grenades GROUP BY ALL),
blind AS (SELECT match_id, CAST(attacker_steamid AS BIGINT) AS steamid,
            count(*) FILTER (attacker_team_num <> user_team_num AND blind_duration >= 1.0) AS n_enemies_flashed,
            count(*) FILTER (attacker_team_num = user_team_num AND attacker_steamid <> user_steamid AND blind_duration >= 1.0) AS n_team_flashed
          FROM raw_blinds GROUP BY ALL),
shots AS (SELECT match_id, CAST(user_steamid AS BIGINT) AS steamid, count(*) AS n_rifle_shots,
            count(*) FILTER (sqrt(user_velocity_X^2 + user_velocity_Y^2) > {MOVING_SPEED}) AS n_rifle_shots_moving
          FROM raw_shots WHERE weapon IN {RIFLES} GROUP BY ALL)
SELECT match_id, steamid, steamid = {user} AS is_user, rank AS rating, n_rounds,
       coalesce(n_kills, 0) AS n_kills, coalesce(n_deaths_all, 0) AS n_deaths, coalesce(n_deaths, 0) AS n_deaths_to_enemies, coalesce(n_assists, 0) AS n_assists,
       round(coalesce(damage, 0) / n_rounds, 1) AS adr,
       round(n_kast_rounds / n_rounds, 3) AS kast_rate,
       round(n_hs_kills / n_kills, 3) AS headshot_rate,
       coalesce(n_opening_wins, 0) AS n_opening_wins, coalesce(n_opening_losses, 0) AS n_opening_losses,
       round(n_traded_deaths / n_deaths, 3) AS traded_death_rate,
       round(n_trade_kills / n_teammate_deaths, 3) AS trade_kill_rate,
       round(n_deaths_at_advantage / n_deaths, 3) AS death_at_advantage_rate,
       round(n_deaths_with_utility / n_deaths, 3) AS unused_utility_death_rate,
       round(coalesce(n_utility, 0) / n_rounds, 2) AS utility_per_round,
       round(coalesce(utility_damage, 0) / n_rounds, 1) AS utility_damage_per_round,
       round(n_enemies_flashed / n_flashes, 2) AS enemies_flashed_per_flash,
       round(n_team_flashed / n_flashes, 2) AS team_flashed_per_flash,
       coalesce(n_flash_assists, 0) AS n_flash_assists,
       round(n_rifle_shots_moving / n_rifle_shots, 3) AS moving_rifle_shot_rate
FROM base
LEFT JOIN kast USING (match_id, steamid) LEFT JOIN kills USING (match_id, steamid) LEFT JOIN deaths USING (match_id, steamid) LEFT JOIN all_deaths USING (match_id, steamid)
LEFT JOIN teammate_deaths USING (match_id, steamid) LEFT JOIN assists USING (match_id, steamid) LEFT JOIN dmg USING (match_id, steamid)
LEFT JOIN util USING (match_id, steamid) LEFT JOIN blind USING (match_id, steamid) LEFT JOIN shots USING (match_id, steamid)""")

# --- G3 output -------------------------------------------------------------------------
show(
    "Edge cases",
    """
SELECT (SELECT count(*) FROM stg_kills) AS kills_total,
       (SELECT count(*) FILTER (is_world_or_self) FROM stg_kills) AS world_or_self_kills,
       (SELECT count(*) FILTER (is_teamkill) FROM stg_kills) AS teamkills,
       (SELECT count(*) FILTER (is_after_round_end) FROM stg_kills) AS kills_after_round_end,
       (SELECT count(*) FROM raw_player_disconnect) AS disconnect_events,
       (SELECT count(*) FROM fct_player_match f JOIN (SELECT match_id, max(round_num) n FROM stg_rounds GROUP BY 1) r USING (match_id) WHERE f.n_rounds < r.n) AS player_matches_missing_rounds,
       (SELECT count(*) FROM raw_player_team WHERE isbot) AS bot_team_events,
       (SELECT count(*) FROM stg_rounds WHERE freeze_end_tick IS NULL OR end_tick IS NULL) AS rounds_missing_boundaries,
       (SELECT list_distinct(list(tickrate)) FROM stg_matches) AS tickrates
""",
)
con.sql(
    "SELECT m.map_name, strftime(m.match_time, '%Y-%m-%d %H:%M') AS match_time_utc, f.* EXCLUDE (match_id, steamid, is_user) FROM fct_player_match f JOIN raw_matches m USING (match_id) WHERE is_user ORDER BY m.match_time"
).write_csv(str(out / "g3_user_per_match.csv"))
metrics = [
    c
    for c in con.sql("SELECT * FROM fct_player_match LIMIT 0").columns
    if c not in ("match_id", "steamid", "is_user", "rating")
]
show(
    "Metric coverage and user vs lobby (all player-matches, unweighted)",
    " UNION ALL ".join(
        f"""SELECT '{c}' AS metric, count({c}) AS n_non_null, round(median({c}) FILTER (is_user), 3) AS user_median,
        round(median({c}) FILTER (NOT is_user), 3) AS lobby_median, round(quantile_cont({c}, 0.25) FILTER (NOT is_user), 3) AS lobby_p25,
        round(quantile_cont({c}, 0.75) FILTER (NOT is_user), 3) AS lobby_p75 FROM fct_player_match"""
        for c in metrics
    ),
)
show(
    "User totals across sample",
    """SELECT count(*) AS matches, sum(n_rounds) AS rounds, sum(n_kills) AS kills, sum(n_deaths) AS deaths,
  round(sum(adr * n_rounds) / sum(n_rounds), 1) AS adr, round(sum(kast_rate * n_rounds) / sum(n_rounds), 3) AS kast FROM fct_player_match WHERE is_user""",
)

# --- G4: when do I die untraded? -------------------------------------------------------
q(f"""CREATE TABLE g4_deaths AS
WITH d AS (
  SELECT k.*, s.alive_own, s.alive_enemy, s.n_grenades_held,
         (k.tick - r.freeze_end_tick) / m.tickrate AS round_time_s, m.map_name
  FROM int_kills k JOIN int_death_state s USING (match_id, tick, victim_steamid)
  JOIN stg_rounds r USING (match_id, round_num) JOIN stg_matches m USING (match_id)),
mate AS (  -- distance to nearest living teammate at the last position sample before the death
  SELECT d.match_id, d.tick, d.victim_steamid, min(sqrt((p.x - d.victim_x)^2 + (p.y - d.victim_y)^2)) AS nearest_mate_dist
  FROM d JOIN stg_positions p ON p.match_id = d.match_id AND p.round_num = d.round_num AND p.side = d.victim_side
       AND p.steamid <> d.victim_steamid AND p.is_alive AND p.tick BETWEEN d.tick - 16 AND d.tick - 1
  GROUP BY ALL)
SELECT d.*, mate.nearest_mate_dist, d.victim_steamid = {user} AS is_user,
  CASE WHEN alive_own > alive_enemy THEN 'advantage' WHEN alive_own = alive_enemy THEN 'even' ELSE 'disadvantage' END AS man_state,
  CASE WHEN alive_own = 1 THEN 'last alive' WHEN mate.nearest_mate_dist IS NULL THEN 'no mate' WHEN mate.nearest_mate_dist < 500 THEN '<500u'
       WHEN mate.nearest_mate_dist < 1000 THEN '500-1000u' ELSE '>1000u' END AS mate_dist_bucket,
  CASE WHEN round_time_s < 20 THEN '0-20s' WHEN round_time_s < 45 THEN '20-45s' WHEN round_time_s < 75 THEN '45-75s' ELSE '75s+' END AS time_bucket
FROM d LEFT JOIN mate USING (match_id, tick, victim_steamid)""")
for dim in [
    "victim_side",
    "is_opening",
    "man_state",
    "mate_dist_bucket",
    "time_bucket",
    "is_bomb_planted",
    "map_name",
]:
    show(
        f"G4 by {dim}: share of deaths untraded, user vs lobby",
        f"""
    SELECT {dim}, count(*) FILTER (is_user) AS user_deaths,
      round(avg(CAST(NOT is_traded_death AS INT)) FILTER (is_user), 2) AS user_untraded_rate,
      count(*) FILTER (NOT is_user) AS lobby_deaths,
      round(avg(CAST(NOT is_traded_death AS INT)) FILTER (NOT is_user), 2) AS lobby_untraded_rate
    FROM g4_deaths GROUP BY 1 ORDER BY 1""",
    )
show(
    "G4: user's untraded deaths, most common situations",
    """
SELECT victim_side, man_state, mate_dist_bucket, count(*) AS n FROM g4_deaths WHERE is_user AND NOT is_traded_death
GROUP BY ALL ORDER BY n DESC LIMIT 8""",
)
con.close()
