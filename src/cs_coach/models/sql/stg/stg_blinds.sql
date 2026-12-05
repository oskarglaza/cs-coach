-- One row per player_blind: attacker_steamid threw the flash, victim_steamid was blinded.
SELECT
    b.match_id,
    r.round_num,
    b.tick,
    b.attacker_steamid,
    side_of(b.attacker_team_num) AS attacker_side,
    b.user_steamid AS victim_steamid,
    side_of(b.user_team_num) AS victim_side,
    b.blind_duration AS blind_duration_s,
    b.entityid AS flash_entity_id,
    b.attacker_team_num <> b.user_team_num AS is_enemy_blind,
    b.attacker_team_num = b.user_team_num AND b.attacker_steamid <> b.user_steamid AS is_team_blind,
    b.attacker_steamid = b.user_steamid AS is_self_blind
FROM raw_blinds AS b
-- An event on a round's first tick happened before the respawn, so it belongs to the round
-- before (a hit there would otherwise make the next one look smaller).
ASOF JOIN stg_rounds AS r ON b.match_id = r.match_id AND b.tick > r.start_tick
WHERE NOT coalesce(b.is_warmup_period, false) AND is_player(b.attacker_steamid)
