-- One row per weapon_fire, with the shooter's horizontal speed (only available inside events).
SELECT
    s.match_id,
    r.round_num,
    s.tick,
    s.user_steamid AS steamid,
    side_of(s.user_team_num) AS side,
    weapon_id(s.weapon) AS weapon,
    sqrt(s.user_velocity_X ^ 2 + s.user_velocity_Y ^ 2) AS speed,
    coalesce(s.user_is_scoped, false) AS is_scoped,
    s.user_yaw AS yaw,
    s.user_pitch AS pitch,
    s.user_X AS x,
    s.user_Y AS y,
    s.user_Z AS z
FROM raw_shots AS s
-- An event on a round's first tick happened before the respawn, so it belongs to the round
-- before (a hit there would otherwise make the next one look smaller).
ASOF JOIN stg_rounds AS r ON s.match_id = r.match_id AND s.tick > r.start_tick
WHERE NOT coalesce(s.is_warmup_period, false) AND is_player(s.user_steamid)
