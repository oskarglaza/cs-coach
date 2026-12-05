-- One row per player_death, assigned to the round whose start it follows.
-- Includes world, self and team kills (flagged); downstream decides which to count.
-- Leaving the server isn't a death: CS2 logs it as a 'world' self-kill on the tick of the
-- disconnect, and those rows are dropped here (ADR 0024). Deaths after the last round has ended
-- (e.g. to the bomb that won it) come after the match is over and are dropped too; deaths after
-- any other round's end still count, as on the scoreboard.
SELECT
    k.match_id,
    r.round_num,
    k.tick,
    k.tick > r.end_tick AS is_after_round_end,
    k.attacker_steamid,
    side_of(k.attacker_team_num) AS attacker_side,
    k.user_steamid AS victim_steamid,
    side_of(k.user_team_num) AS victim_side,
    k.assister_steamid,
    side_of(k.assister_team_num) AS assister_side,
    weapon_id(k.weapon) AS weapon,
    coalesce(k.headshot, false) AS is_headshot,
    coalesce(k.assistedflash, false) AS is_flash_assist,
    coalesce(k.penetrated, 0) > 0 AS is_wallbang,
    coalesce(k.thrusmoke, false) AS is_through_smoke,
    coalesce(k.attackerblind, false) AS is_attacker_blind,
    coalesce(k.noscope, false) AS is_noscope,
    coalesce(k.is_bomb_planted, false) AS is_bomb_planted,
    k.distance,
    k.attacker_X AS attacker_x,
    k.attacker_Y AS attacker_y,
    k.attacker_Z AS attacker_z,
    k.user_X AS victim_x,
    k.user_Y AS victim_y,
    k.user_Z AS victim_z,
    NOT is_player(k.attacker_steamid) OR k.attacker_steamid = k.user_steamid AS is_world_or_self,
    is_player(k.attacker_steamid)
        AND k.attacker_steamid <> k.user_steamid
        AND k.attacker_team_num = k.user_team_num AS is_teamkill
FROM raw_kills AS k
-- An event on a round's first tick happened before the respawn, so it belongs to the round
-- before (a hit there would otherwise make the next one look smaller).
ASOF JOIN stg_rounds AS r ON k.match_id = r.match_id AND k.tick > r.start_tick
WHERE NOT coalesce(k.is_warmup_period, false)
    AND NOT (r.next_start_tick IS NULL AND k.tick > r.end_tick)
    AND NOT (
        weapon_id(k.weapon) = 'world'
        AND k.attacker_steamid = k.user_steamid
        AND EXISTS (
            SELECT 1 FROM raw_disconnects AS d
            WHERE d.match_id = k.match_id AND d.tick = k.tick AND d.user_steamid = k.user_steamid
        )
    )
