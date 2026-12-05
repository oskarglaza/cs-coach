-- One row per round, assembled from the round events (ADR 0022). round_num is 1-based.
-- round_start/round_end carry the round number; freeze end and buy time end only carry
-- total_rounds_played, which is one less. Warm-up events are dropped. A round that ends in a
-- surrender during freeze time has no freeze end; its freeze time ends with the round, as the
-- scoreboard (and csda) still count it.
WITH ev AS (
    SELECT * FROM raw_round_events WHERE NOT coalesce(is_warmup_period, false)
),
starts AS (
    SELECT match_id, CAST(round AS BIGINT) AS round_num, min(tick) AS start_tick
    FROM ev WHERE event = 'round_start' GROUP BY ALL
),
freeze_ends AS (
    SELECT match_id, total_rounds_played + 1 AS round_num, min(tick) AS freeze_end_tick
    FROM ev WHERE event = 'round_freeze_end' GROUP BY ALL
),
buytime_ends AS (
    SELECT match_id, total_rounds_played + 1 AS round_num, min(tick) AS buytime_end_tick
    FROM ev WHERE event = 'buytime_ended' GROUP BY ALL
),
ends AS (
    SELECT
        match_id,
        CAST(round AS BIGINT) AS round_num,
        min(tick) AS end_tick,
        arg_min(winner, tick) AS winner_side,
        arg_min(reason, tick) AS end_reason
    FROM ev WHERE event = 'round_end' GROUP BY ALL
)
SELECT
    s.match_id,
    s.round_num,
    s.start_tick,
    coalesce(
        f.freeze_end_tick, CASE WHEN e.end_reason LIKE '%surrender' THEN e.end_tick END
    ) AS freeze_end_tick,
    b.buytime_end_tick,
    e.end_tick,
    lead(s.start_tick) OVER (PARTITION BY s.match_id ORDER BY s.round_num) AS next_start_tick,
    e.winner_side,
    e.end_reason
FROM starts AS s
LEFT JOIN freeze_ends AS f USING (match_id, round_num)
LEFT JOIN buytime_ends AS b USING (match_id, round_num)
LEFT JOIN ends AS e USING (match_id, round_num)
