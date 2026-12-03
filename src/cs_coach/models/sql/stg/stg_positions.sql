-- Player positions at 4 Hz. is_live: between freeze end and round end.
SELECT
    p.match_id,
    r.round_num,
    p.tick,
    p.tick BETWEEN r.freeze_end_tick AND r.end_tick AS is_live,
    p.steamid,
    side_of(p.team_num) AS side,
    coalesce(p.is_alive, false) AS is_alive,
    p.health,
    p.X AS x,
    p.Y AS y,
    p.Z AS z,
    p.yaw,
    p.pitch
FROM raw_positions AS p
ASOF JOIN stg_rounds AS r ON p.match_id = r.match_id AND p.tick >= r.start_tick
WHERE is_player(p.steamid)
