-- One row per player per match: the counts behind every metric, and the metric as a rate or a
-- per-round value. Counts stay next to rates because shrinkage (ADR 0011) needs both.
-- A rate is NULL when its denominator is 0 (e.g. no deaths → no traded-death rate).
WITH r AS (
    SELECT
        match_id,
        steamid,
        count(*) AS n_rounds,
        count(*) FILTER (side = 'CT') AS n_rounds_ct,
        count(*) FILTER (side = 'T') AS n_rounds_t,
        count(*) FILTER (is_round_won) AS n_rounds_won,
        CAST(sum(n_kills) AS BIGINT) AS n_kills,
        CAST(sum(n_hs_kills) AS BIGINT) AS n_hs_kills,
        CAST(sum(n_deaths) AS BIGINT) AS n_deaths,
        CAST(sum(n_deaths_to_enemies) AS BIGINT) AS n_deaths_to_enemies,
        CAST(sum(n_assists) AS BIGINT) AS n_assists,
        CAST(sum(n_flash_assists) AS BIGINT) AS n_flash_assists,
        CAST(sum(damage) AS BIGINT) AS damage,
        CAST(sum(utility_damage) AS BIGINT) AS utility_damage,
        count(*) FILTER (is_kast) AS n_kast_rounds,
        count(*) FILTER (is_opening_kill OR is_opening_death) AS n_opening_attempts,
        count(*) FILTER (is_opening_kill) AS n_opening_wins,
        count(*) FILTER ((is_opening_kill OR is_opening_death) AND side = 'CT')
            AS n_opening_attempts_ct,
        count(*) FILTER (is_opening_kill AND side = 'CT') AS n_opening_wins_ct,
        count(*) FILTER ((is_opening_kill OR is_opening_death) AND side = 'T')
            AS n_opening_attempts_t,
        count(*) FILTER (is_opening_kill AND side = 'T') AS n_opening_wins_t,
        count(*) FILTER (is_traded_death) AS n_traded_deaths,
        CAST(sum(n_trade_kills) AS BIGINT) AS n_trade_kills,
        CAST(sum(n_trade_opportunities) AS BIGINT) AS n_trade_opportunities,
        count(*) FILTER (is_death_at_advantage) AS n_deaths_at_advantage,
        count(*) FILTER (is_death_with_utility) AS n_deaths_with_utility,
        CAST(sum(n_grenades_thrown) AS BIGINT) AS n_grenades_thrown,
        CAST(sum(n_flashes) AS BIGINT) AS n_flashes,
        CAST(sum(n_smokes) AS BIGINT) AS n_smokes,
        CAST(sum(n_he) AS BIGINT) AS n_he,
        CAST(sum(n_fires) AS BIGINT) AS n_fires,
        CAST(sum(n_decoys) AS BIGINT) AS n_decoys,
        CAST(sum(n_enemies_flashed) AS BIGINT) AS n_enemies_flashed,
        CAST(sum(n_teammates_flashed) AS BIGINT) AS n_teammates_flashed,
        CAST(sum(n_rifle_shots) AS BIGINT) AS n_rifle_shots,
        CAST(sum(n_rifle_shots_moving) AS BIGINT) AS n_rifle_shots_moving
    FROM fct_player_round
    GROUP BY ALL
)
SELECT
    pm.match_id,
    pm.steamid,
    pm.is_user,
    pm.mode,
    pm.rating,
    pm.skill_group,
    m.map_name,
    m.match_time,
    r.* EXCLUDE (match_id, steamid),
    r.n_rounds - r.n_rounds_won AS n_rounds_lost,
    -- Core
    r.damage / r.n_rounds AS adr,
    r.n_kast_rounds / r.n_rounds AS kast_rate,
    r.n_hs_kills / nullif(r.n_kills, 0) AS headshot_rate,
    -- Duels and trading
    r.n_opening_wins / nullif(r.n_opening_attempts, 0) AS opening_win_rate,
    r.n_opening_attempts / r.n_rounds AS opening_attempt_rate,
    r.n_traded_deaths / nullif(r.n_deaths_to_enemies, 0) AS traded_death_rate,
    r.n_trade_kills / nullif(r.n_trade_opportunities, 0) AS trade_kill_rate,
    r.n_deaths_at_advantage / nullif(r.n_deaths_to_enemies, 0) AS death_at_advantage_rate,
    -- Utility
    r.n_deaths_with_utility / nullif(r.n_deaths_to_enemies, 0) AS unused_utility_death_rate,
    r.n_grenades_thrown / r.n_rounds AS grenades_per_round,
    r.utility_damage / r.n_rounds AS utility_damage_per_round,
    r.n_enemies_flashed / nullif(r.n_flashes, 0) AS enemies_flashed_per_flash,
    r.n_teammates_flashed / nullif(r.n_flashes, 0) AS teammates_flashed_per_flash,
    -- Aim discipline
    r.n_rifle_shots_moving / nullif(r.n_rifle_shots, 0) AS moving_rifle_shot_rate
FROM stg_player_matches AS pm
JOIN r USING (match_id, steamid)
JOIN stg_matches AS m USING (match_id)
