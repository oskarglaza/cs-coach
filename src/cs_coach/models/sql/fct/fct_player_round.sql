-- One row per player per round played. Counts only; rates are built in fct_player_match.
-- KAST: a Kill, an Assist, Survived (no death before the round ended) or was Traded.
WITH pr AS (SELECT * FROM stg_player_rounds),
kills AS (
    SELECT
        match_id, round_num, attacker_steamid AS steamid,
        count(*) AS n_kills,
        count(*) FILTER (is_headshot) AS n_hs_kills,
        count(*) FILTER (is_trade_kill) AS n_trade_kills,
        bool_or(is_opening) AS is_opening_kill
    FROM int_kills GROUP BY ALL
),
enemy_deaths AS (
    SELECT
        k.match_id, k.round_num, k.victim_steamid AS steamid,
        count(*) AS n_deaths_to_enemies,
        bool_or(k.is_opening) AS is_opening_death,
        bool_or(k.is_traded_death) AS is_traded_death,
        bool_or(s.n_alive_own > s.n_alive_enemy) AS is_death_at_advantage,
        bool_or(s.victim_n_grenades > 0) AS is_death_with_utility,
        bool_or(s.victim_n_damage_grenades > 0) AS is_death_with_damage_grenade,
        min(k.tick) AS first_death_tick
    FROM int_kills AS k
    LEFT JOIN int_kill_state AS s USING (match_id, tick, victim_steamid)
    GROUP BY ALL
),
all_deaths AS (  -- scoreboard deaths: also bomb, fall, world and self kills
    SELECT
        match_id, round_num, victim_steamid AS steamid,
        count(*) AS n_deaths,
        bool_or(NOT is_after_round_end) AS has_died_in_round
    FROM stg_kills GROUP BY ALL
),
assists AS (
    SELECT
        match_id, round_num, assister_steamid AS steamid,
        count(*) AS n_assists,
        count(*) FILTER (is_flash_assist) AS n_flash_assists
    FROM int_kills WHERE assister_steamid IS NOT NULL GROUP BY ALL
),
all_deaths_ticks AS (
    SELECT match_id, round_num, victim_steamid AS steamid, min(tick) AS first_death_tick
    FROM stg_kills GROUP BY ALL
),
trade_chances AS (  -- a teammate died to an enemy while this player was still alive
    SELECT pr.match_id, pr.round_num, pr.steamid, count(*) AS n_trade_opportunities
    FROM pr
    JOIN int_kills AS k
        ON k.match_id = pr.match_id
        AND k.round_num = pr.round_num
        AND k.victim_side = pr.side
        AND k.victim_steamid <> pr.steamid
        AND NOT k.is_after_round_end
    LEFT JOIN all_deaths_ticks AS d
        ON d.match_id = pr.match_id AND d.round_num = pr.round_num AND d.steamid = pr.steamid
    WHERE d.first_death_tick IS NULL OR d.first_death_tick > k.tick
    GROUP BY ALL
),
dmg AS (
    SELECT
        d.match_id, d.round_num, d.attacker_steamid AS steamid,
        CAST(sum(d.damage) AS BIGINT) AS damage,
        CAST(coalesce(sum(d.damage) FILTER (w.weapon_class IN ('grenade', 'fire')), 0) AS BIGINT)
            AS utility_damage
    FROM stg_damages AS d
    LEFT JOIN stg_weapons AS w USING (weapon)
    WHERE d.is_enemy_damage
    GROUP BY ALL
),
util AS (
    SELECT
        match_id, round_num, steamid,
        count(*) AS n_grenades_thrown,
        count(*) FILTER (grenade = 'flash') AS n_flashes,
        count(*) FILTER (grenade = 'smoke') AS n_smokes,
        count(*) FILTER (grenade = 'he') AS n_he,
        count(*) FILTER (grenade = 'fire') AS n_fires,
        count(*) FILTER (grenade = 'decoy') AS n_decoys
    FROM stg_grenades GROUP BY ALL
),
blind AS (
    SELECT
        b.match_id, b.round_num, b.attacker_steamid AS steamid,
        count(*) FILTER (b.is_enemy_blind AND b.blind_duration_s >= s.flash_min_blind_s)
            AS n_enemies_flashed,
        count(*) FILTER (b.is_team_blind AND b.blind_duration_s >= s.flash_min_blind_s)
            AS n_teammates_flashed
    FROM stg_blinds AS b CROSS JOIN coach_settings AS s
    GROUP BY ALL
),
shots AS (
    SELECT
        sh.match_id, sh.round_num, sh.steamid,
        count(*) AS n_rifle_shots,
        count(*) FILTER (sh.speed > s.moving_speed) AS n_rifle_shots_moving
    FROM stg_shots AS sh
    JOIN stg_weapons AS w USING (weapon)
    CROSS JOIN coach_settings AS s
    WHERE w.weapon_class = 'rifle'
    GROUP BY ALL
)
SELECT
    pr.match_id,
    pr.round_num,
    pr.steamid,
    pr.side,
    r.winner_side = pr.side AS is_round_won,
    coalesce(k.n_kills, 0) AS n_kills,
    coalesce(k.n_hs_kills, 0) AS n_hs_kills,
    coalesce(ad.n_deaths, 0) AS n_deaths,
    coalesce(ed.n_deaths_to_enemies, 0) AS n_deaths_to_enemies,
    coalesce(a.n_assists, 0) AS n_assists,
    coalesce(a.n_flash_assists, 0) AS n_flash_assists,
    coalesce(dm.damage, 0) AS damage,
    coalesce(dm.utility_damage, 0) AS utility_damage,
    coalesce(k.is_opening_kill, false) AS is_opening_kill,
    coalesce(ed.is_opening_death, false) AS is_opening_death,
    coalesce(ed.is_traded_death, false) AS is_traded_death,
    coalesce(ed.is_death_at_advantage, false) AS is_death_at_advantage,
    coalesce(ed.is_death_with_utility, false) AS is_death_with_utility,
    -- Evidence flags (ADR 0026): rounds a debrief can point the user to.
    coalesce(ed.n_deaths_to_enemies, 0) > 0 AND NOT coalesce(ed.is_traded_death, false)
        AS is_untraded_death,
    coalesce(ed.is_death_with_damage_grenade, false) AS is_death_with_damage_grenade,
    ed.first_death_tick,
    coalesce(k.n_trade_kills, 0) AS n_trade_kills,
    coalesce(tc.n_trade_opportunities, 0) AS n_trade_opportunities,
    NOT coalesce(ad.has_died_in_round, false) AS has_survived,
    coalesce(k.n_kills, 0) > 0
        OR coalesce(a.n_assists, 0) > 0
        OR NOT coalesce(ad.has_died_in_round, false)
        OR coalesce(ed.is_traded_death, false) AS is_kast,
    coalesce(u.n_grenades_thrown, 0) AS n_grenades_thrown,
    coalesce(u.n_flashes, 0) AS n_flashes,
    coalesce(u.n_smokes, 0) AS n_smokes,
    coalesce(u.n_he, 0) AS n_he,
    coalesce(u.n_fires, 0) AS n_fires,
    coalesce(u.n_decoys, 0) AS n_decoys,
    coalesce(b.n_enemies_flashed, 0) AS n_enemies_flashed,
    coalesce(b.n_teammates_flashed, 0) AS n_teammates_flashed,
    coalesce(sh.n_rifle_shots, 0) AS n_rifle_shots,
    coalesce(sh.n_rifle_shots_moving, 0) AS n_rifle_shots_moving
FROM pr
JOIN stg_rounds AS r USING (match_id, round_num)
LEFT JOIN kills AS k USING (match_id, round_num, steamid)
LEFT JOIN enemy_deaths AS ed USING (match_id, round_num, steamid)
LEFT JOIN all_deaths AS ad USING (match_id, round_num, steamid)
LEFT JOIN assists AS a USING (match_id, round_num, steamid)
LEFT JOIN trade_chances AS tc USING (match_id, round_num, steamid)
LEFT JOIN dmg AS dm USING (match_id, round_num, steamid)
LEFT JOIN util AS u USING (match_id, round_num, steamid)
LEFT JOIN blind AS b USING (match_id, round_num, steamid)
LEFT JOIN shots AS sh USING (match_id, round_num, steamid)
