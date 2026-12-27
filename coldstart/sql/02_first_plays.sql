-- One row per listener and track: how the first play started and whether the listener came back.
-- Run for one range of listeners at a time to stay inside the memory limit.
INSERT INTO first_play
WITH listens AS (
    SELECT uid, item, t, day, rec, pct, len,
           row_number() OVER w AS n,
           first_value(day) OVER w AS d0
    FROM events
    WHERE kind = 'listen' AND uid >= $lo AND uid < $hi
    -- ties inside one 5-second bin: the longer play counts as the first
    WINDOW w AS (PARTITION BY uid, item ORDER BY t, pct DESC, rec)
), feedback AS (
    SELECT uid, item, min(t) AS t_feedback
    FROM events WHERE kind <> 'listen' AND uid >= $lo AND uid < $hi GROUP BY ALL
), pairs AS (
    SELECT uid, item,
           min(t) AS t0, any_value(d0) AS d0,
           bool_or(rec)  FILTER (n = 1) AS rec,
           max(pct)      FILTER (n = 1) AS pct0,
           max(len)      FILTER (n = 1) AS len,
           count(*)::UINTEGER AS listens,
           min(day) FILTER (pct >= 50 AND day > d0) AS back_day,                -- first return, a later day
           min(day) FILTER (pct >= 50 AND day > d0 AND NOT rec) AS back_day_organic,
           count(DISTINCT day) FILTER (pct >= 50 AND day > d0 AND day <= d0 + 30)::UTINYINT AS back_days_30
    FROM listens GROUP BY uid, item
)
SELECT p.*, coalesce(f.t_feedback <= p.t0, false) AS feedback_before
FROM pairs p LEFT JOIN feedback f USING (uid, item);
