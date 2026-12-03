-- One row per bomb event; event is the name without its 'bomb_' prefix (planted, defused, ...).
SELECT
    b.match_id,
    r.round_num,
    b.tick,
    regexp_replace(b.event, '^bomb_', '') AS event,
    b.user_steamid AS steamid,
    side_of(b.user_team_num) AS side,
    CAST(b.site AS BIGINT) AS site,
    coalesce(b.haskit, false) AS has_kit,
    b.user_X AS x,
    b.user_Y AS y,
    b.user_Z AS z
FROM raw_bomb_events AS b
ASOF JOIN stg_rounds AS r ON b.match_id = r.match_id AND b.tick >= r.start_tick
WHERE NOT coalesce(b.is_warmup_period, false)
