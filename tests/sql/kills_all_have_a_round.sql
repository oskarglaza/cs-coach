-- No kill is lost when assigning rounds (none happen before the first round starts).
SELECT r.match_id, r.n_raw, s.n_stg
FROM (SELECT match_id, count(*) AS n_raw FROM raw_kills WHERE NOT coalesce(is_warmup_period, false) GROUP BY 1) AS r
LEFT JOIN (SELECT match_id, count(*) AS n_stg FROM stg_kills GROUP BY 1) AS s USING (match_id)
WHERE r.n_raw <> coalesce(s.n_stg, 0)
