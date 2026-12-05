-- One row per thrown grenade, at its detonation (fire: when it starts burning).
SELECT
    g.match_id,
    r.round_num,
    g.tick,
    g.user_steamid AS steamid,
    side_of(g.user_team_num) AS side,
    CASE g.event
        WHEN 'smokegrenade_detonate' THEN 'smoke'
        WHEN 'flashbang_detonate' THEN 'flash'
        WHEN 'hegrenade_detonate' THEN 'he'
        WHEN 'inferno_startburn' THEN 'fire'
        WHEN 'decoy_started' THEN 'decoy'
    END AS grenade,
    g.entityid AS entity_id,
    g.x,
    g.y,
    g.z
FROM raw_grenades AS g
-- An event on a round's first tick happened before the respawn, so it belongs to the round
-- before (a hit there would otherwise make the next one look smaller).
ASOF JOIN stg_rounds AS r ON g.match_id = r.match_id AND g.tick > r.start_tick
WHERE NOT coalesce(g.is_warmup_period, false) AND is_player(g.user_steamid)
