-- Round state just before each enemy kill (ADR 0013), from both sides and from the victim's view.
WITH sides AS (
    SELECT
        match_id,
        kill_tick,
        count(*) FILTER (is_alive AND side = 'CT') AS n_alive_ct,
        count(*) FILTER (is_alive AND side = 'T') AS n_alive_t,
        coalesce(sum(health) FILTER (is_alive AND side = 'CT'), 0) AS hp_ct,
        coalesce(sum(health) FILTER (is_alive AND side = 'T'), 0) AS hp_t,
        coalesce(sum(equip_value) FILTER (is_alive AND side = 'CT'), 0) AS equip_value_ct,
        coalesce(sum(equip_value) FILTER (is_alive AND side = 'T'), 0) AS equip_value_t
    FROM stg_kill_state
    GROUP BY ALL
)
SELECT
    k.match_id,
    k.round_num,
    k.tick,
    k.victim_steamid,
    s.n_alive_ct,
    s.n_alive_t,
    s.hp_ct,
    s.hp_t,
    s.equip_value_ct,
    s.equip_value_t,
    k.is_bomb_planted,
    CASE k.victim_side WHEN 'CT' THEN s.n_alive_ct ELSE s.n_alive_t END AS n_alive_own,
    CASE k.victim_side WHEN 'CT' THEN s.n_alive_t ELSE s.n_alive_ct END AS n_alive_enemy,
    v.health AS victim_health,
    v.equip_value AS victim_equip_value,
    v.n_grenades AS victim_n_grenades,
    v.n_damage_grenades AS victim_n_damage_grenades,
    v.inventory AS victim_inventory
FROM int_kills AS k
LEFT JOIN sides AS s ON s.match_id = k.match_id AND s.kill_tick = k.tick
LEFT JOIN stg_kill_state AS v
    ON v.match_id = k.match_id AND v.kill_tick = k.tick AND v.steamid = k.victim_steamid
