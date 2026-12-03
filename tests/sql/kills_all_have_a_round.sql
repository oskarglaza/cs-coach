-- No kill is lost when assigning rounds (none happen before the first round starts).
-- Disconnects logged as 'world' self-kills are dropped on purpose (ADR 0024).
SELECT r.match_id, r.n_raw, s.n_stg
FROM (SELECT match_id, count(*) AS n_raw FROM raw_kills AS k
    WHERE NOT coalesce(is_warmup_period, false)
        AND NOT EXISTS (
            SELECT 1 FROM raw_disconnects AS d
            WHERE d.match_id = k.match_id AND d.tick = k.tick AND d.user_steamid = k.user_steamid
                AND k.attacker_steamid = k.user_steamid AND k.weapon = 'world'
        )
    GROUP BY 1) AS r
LEFT JOIN (SELECT match_id, count(*) AS n_stg FROM stg_kills GROUP BY 1) AS s USING (match_id)
WHERE r.n_raw <> coalesce(s.n_stg, 0)
