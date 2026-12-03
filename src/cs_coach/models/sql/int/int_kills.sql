-- Kills of an enemy (no world, self or team kills), with opening and trade flags.
-- A death is traded when the killer dies to the victim's team within the trade window
-- (ADR 0021); the kill that does it is a trade kill. Windows may cross the round end.
WITH k AS (
    SELECT k.*, m.tickrate, round(m.tickrate * s.trade_window_s) AS window_ticks
    FROM stg_kills AS k
    JOIN stg_matches AS m USING (match_id)
    CROSS JOIN coach_settings AS s
    WHERE NOT k.is_world_or_self AND NOT k.is_teamkill
),
traded AS (  -- the first kill that avenged each death
    SELECT k.match_id, k.tick, k.victim_steamid, min(t.tick) AS traded_at_tick
    FROM k
    JOIN k AS t
        ON t.match_id = k.match_id
        AND t.victim_steamid = k.attacker_steamid
        AND t.attacker_side = k.victim_side
        AND t.tick > k.tick
        AND t.tick <= k.tick + k.window_ticks
    GROUP BY ALL
),
trade_kills AS (  -- kills that avenged a teammate's death
    SELECT DISTINCT t.match_id, t.tick, t.victim_steamid
    FROM k AS t
    JOIN k
        ON k.match_id = t.match_id
        AND k.attacker_steamid = t.victim_steamid
        AND k.victim_side = t.attacker_side
        AND k.tick < t.tick
        AND k.tick >= t.tick - t.window_ticks
)
SELECT
    k.match_id,
    k.round_num,
    k.tick,
    ticks_to_s(k.tick - r.freeze_end_tick, k.tickrate) AS round_time_s,
    k.is_after_round_end,
    k.attacker_steamid,
    k.attacker_side,
    k.victim_steamid,
    k.victim_side,
    -- An assist on a teammate's death to the enemy isn't one (spike 0001 G3).
    CASE WHEN k.assister_side <> k.victim_side THEN k.assister_steamid END AS assister_steamid,
    k.is_flash_assist AND k.assister_side <> k.victim_side AS is_flash_assist,
    k.weapon,
    w.weapon_class,
    k.is_headshot,
    k.is_wallbang,
    k.is_through_smoke,
    k.is_attacker_blind,
    k.is_noscope,
    k.is_bomb_planted,
    k.distance,
    k.attacker_x,
    k.attacker_y,
    k.victim_x,
    k.victim_y,
    row_number() OVER (
        PARTITION BY k.match_id, k.round_num ORDER BY k.tick, k.victim_steamid
    ) = 1 AS is_opening,
    tr.traded_at_tick IS NOT NULL AS is_traded_death,
    tr.traded_at_tick,
    tk.tick IS NOT NULL AS is_trade_kill
FROM k
JOIN stg_rounds AS r USING (match_id, round_num)
LEFT JOIN stg_weapons AS w USING (weapon)
LEFT JOIN traded AS tr USING (match_id, tick, victim_steamid)
LEFT JOIN trade_kills AS tk USING (match_id, tick, victim_steamid)
