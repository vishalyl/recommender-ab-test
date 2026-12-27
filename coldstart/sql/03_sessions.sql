-- Sessions (no gap over 30 minutes between listens) and one row per listener and day.
INSERT INTO sessions
WITH gaps AS (
    SELECT uid, t, day, rec, pct, len,
           coalesce(t - lag(t) OVER (PARTITION BY uid ORDER BY t) > 1800, true) AS opens
    FROM events WHERE kind = 'listen' AND uid >= $lo AND uid < $hi
), numbered AS (
    SELECT *, sum(opens::INT) OVER (PARTITION BY uid ORDER BY t ROWS UNBOUNDED PRECEDING) AS s FROM gaps
)
SELECT uid, s::UINTEGER AS session, min(t) AS t_start, min(day) AS day, count(*)::UINTEGER AS listens,
       sum(least(pct, 100) / 100.0 * len)::FLOAT AS seconds, avg(rec::INT)::FLOAT AS rec_share
FROM numbered GROUP BY uid, s;
