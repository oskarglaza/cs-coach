-- One row per player_hurt. dmg_health is uncapped (a 400-damage AWP hit on a 20 HP player says
-- 400), so damage is the drop in the victim's health since their previous hit this round
-- (players spawn with 100). Hits in the same tick are ordered by remaining health, highest first.
SELECT
    d.match_id,
    r.round_num,
    d.tick,
    d.attacker_steamid,
    side_of(d.attacker_team_num) AS attacker_side,
    d.user_steamid AS victim_steamid,
    side_of(d.user_team_num) AS victim_side,
    weapon_id(d.weapon) AS weapon,
    d.hitgroup,
    d.dmg_health AS dmg_health_raw,
    d.dmg_armor,
    d.health AS victim_health_after,
    coalesce(
        lag(d.health) OVER (
            PARTITION BY d.match_id, r.round_num, d.user_steamid
            ORDER BY d.tick, d.health DESC
        ),
        100
    ) - d.health AS damage,
    is_player(d.attacker_steamid)
        AND d.attacker_steamid <> d.user_steamid
        AND d.attacker_team_num <> d.user_team_num AS is_enemy_damage,
    is_player(d.attacker_steamid)
        AND d.attacker_steamid <> d.user_steamid
        AND d.attacker_team_num = d.user_team_num AS is_team_damage
FROM raw_damages AS d
-- An event on a round's first tick happened before the respawn, so it belongs to the round
-- before (a hit there would otherwise make the next one look smaller).
ASOF JOIN stg_rounds AS r ON d.match_id = r.match_id AND d.tick > r.start_tick
WHERE NOT coalesce(d.is_warmup_period, false)
