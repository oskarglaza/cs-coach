-- Every player's state one tick before a kill (ADR 0013). kill_tick is the kill it belongs to.
SELECT
    s.match_id,
    s.tick + 1 AS kill_tick,
    s.tick,
    s.steamid,
    side_of(s.team_num) AS side,
    coalesce(s.is_alive, false) AS is_alive,
    s.health,
    s.armor_value AS armor,
    coalesce(s.has_helmet, false) AS has_helmet,
    coalesce(s.has_defuser, false) AS has_defuser,
    s.current_equip_value AS equip_value,
    s.inventory,
    len(list_filter(
        coalesce(s.inventory, []),
        lambda i: i IN (
            'Flashbang', 'Smoke Grenade', 'High Explosive Grenade', 'Molotov',
            'Incendiary Grenade', 'Decoy Grenade'
        )
    )) AS n_grenades,
    len(list_filter(
        coalesce(s.inventory, []),
        lambda i: i IN ('High Explosive Grenade', 'Molotov', 'Incendiary Grenade')
    )) AS n_damage_grenades
FROM raw_kill_state AS s
WHERE is_player(s.steamid)
