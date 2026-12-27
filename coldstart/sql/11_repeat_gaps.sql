-- Repeats of a track by hours since the listener last played it, split by how the repeat started.
-- 2,000 listeners in a fixed random order. Exploratory: written after the return curve showed a bend at day 10.
-- Gaps over 312 hours are not needed; the last 13 days are dropped as starting points so that every gap could be seen.
WITH chosen AS (
    SELECT uid FROM (SELECT DISTINCT uid FROM first_play) ORDER BY hash(uid, 11), uid LIMIT 2000
), plays AS (
    SELECT uid, rec, t, lag(t) OVER (PARTITION BY uid, item ORDER BY t) AS before
    FROM events SEMI JOIN chosen USING (uid) WHERE kind = 'listen'
)
SELECT uid, rec, ((t - before) // 3600)::INT AS hour, (before // (60 * 86400))::INT AS period, count(*)::INT AS repeats
FROM plays WHERE before IS NOT NULL AND before < 287 * 86400 AND t - before < 312 * 3600 AND t - before >= 144 * 3600
GROUP BY ALL ORDER BY ALL;
