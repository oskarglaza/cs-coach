-- Each player's money and kit at freeze end and at buy time end, per round. Snapshots are
-- matched to the round's own boundary ticks, which drops the warm-up buy time snapshot.
SELECT
    e.match_id,
    r.round_num,
    e.snapshot,
    e.tick,
    e.steamid,
    side_of(e.team_num) AS side,
    e.balance,
    e.cash_spent_this_round AS cash_spent,
    e.current_equip_value AS equip_value,
    e.round_start_equip_value,
    e.inventory
FROM raw_player_round_economy AS e
JOIN stg_rounds AS r
    ON e.match_id = r.match_id
    AND e.tick = CASE e.snapshot WHEN 'freeze_end' THEN r.freeze_end_tick ELSE r.buytime_end_tick END
WHERE is_player(e.steamid)
