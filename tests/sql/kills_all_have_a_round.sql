-- No kill is lost when assigning rounds (none happen before the first round starts).
-- Dropped on purpose: disconnects logged as 'world' self-kills (ADR 0024), and deaths after the
-- last round has ended, when the match is over.
SELECT r.match_id, r.n_raw, s.n_stg
FROM (SELECT match_id, count(*) AS n_raw FROM raw_kills AS k
    WHERE NOT coalesce(is_warmup_period, false)
        AND NOT EXISTS (
            SELECT 1 FROM raw_disconnects AS d
            WHERE d.match_id = k.match_id AND d.tick = k.tick AND d.user_steamid = k.user_steamid
                AND k.attacker_steamid = k.user_steamid AND k.weapon = 'world'
        )
        AND k.tick <= (
            SELECT max(e.tick) FROM raw_round_events AS e
            WHERE e.match_id = k.match_id AND e.event = 'round_end'
                AND NOT coalesce(e.is_warmup_period, false)
        )
    GROUP BY 1) AS r
LEFT JOIN (SELECT match_id, count(*) AS n_stg FROM stg_kills GROUP BY 1) AS s USING (match_id)
WHERE r.n_raw <> coalesce(s.n_stg, 0)
