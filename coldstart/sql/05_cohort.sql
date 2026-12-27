-- First plays that can be compared: at least 60 days of listener history, 30 days of follow-up, no like or
-- dislike of the track before. Every covariate is measured BEFORE the day of the first play.
INSERT INTO cohort
WITH listener AS (
    SELECT uid, min(day) AS start_day FROM listener_day WHERE uid >= $lo AND uid < $hi GROUP BY uid
), habits AS (                         -- the listener's previous 7 days, and the next 7 for the negative control
    SELECT uid, day,
           sum(listens)     OVER before AS prior_listens,
           sum(rec_listens) OVER before AS prior_rec,
           sum(new_tracks)  OVER before AS prior_new,
           sum(listens)     OVER after  AS next_listens
    FROM listener_day WHERE uid >= $lo AND uid < $hi
    WINDOW before AS (PARTITION BY uid ORDER BY day::INT RANGE BETWEEN 7 PRECEDING AND 1 PRECEDING),
           after  AS (PARTITION BY uid ORDER BY day::INT RANGE BETWEEN 1 FOLLOWING AND 7 FOLLOWING)
), base AS (
    SELECT f.* FROM first_play f JOIN listener l USING (uid)
    WHERE f.uid >= $lo AND f.uid < $hi AND f.d0 BETWEEN 60 AND 269
      AND f.d0 - l.start_day >= 60 AND NOT f.feedback_before
), popularity AS (                     -- the four complete weeks before the week of the first play
    SELECT k.item, k.week, sum(w.listeners) AS pop, sum(w.plays) AS plays,
           sum(w.plays * w.organic_share) / sum(w.plays) AS organic
    FROM (SELECT DISTINCT item, d0 // 7 AS week FROM base) k
    JOIN item_week w ON w.item = k.item AND w.week BETWEEN k.week - 4 AND k.week - 1
    GROUP BY ALL
), own AS (                            -- this track's own plays in the next 7 days, to leave out of the control
    SELECT b.uid, b.item, count(*) AS own_next
    FROM base b JOIN events e ON e.uid = b.uid AND e.item = b.item
    WHERE e.uid >= $lo AND e.uid < $hi AND e.kind = 'listen' AND e.day BETWEEN b.d0 + 1 AND b.d0 + 7
    GROUP BY ALL
)
SELECT b.uid, b.item, b.d0, b.rec, b.pct0, b.len,
       coalesce(b.back_day - b.d0 <= 30, false)          AS back30,
       coalesce(b.back_day_organic - b.d0 <= 30, false)  AS back30_organic,
       coalesce(b.back_day - b.d0 <= 7, false)           AS back7,
       b.back_days_30,
       coalesce(p.pop, 0)                                AS pop,
       coalesce(p.plays / p.pop, 0)                      AS plays_per_listener,
       p.organic                                         AS track_organic,   -- empty when nobody played it lately
       b.d0 - i.first_day                                AS track_age,
       i.first_day < 30                                  AS track_old,       -- age unknown: in the log from the start
       (b.t0 // 3600) % 24                               AS hour,
       coalesce(h.prior_listens, 0)                      AS prior_listens,
       h.prior_rec / h.prior_listens                     AS prior_rec_share,
       h.prior_new / h.prior_listens                     AS prior_new_share,
       coalesce(h.next_listens, 0) - coalesce(o.own_next, 0) AS other_next_listens,
       b.t0 - s.t_start                                  AS session_seconds
FROM base b
JOIN item_first i USING (item)
LEFT JOIN popularity p ON p.item = b.item AND p.week = b.d0 // 7
LEFT JOIN habits h ON h.uid = b.uid AND h.day = b.d0
LEFT JOIN own o ON o.uid = b.uid AND o.item = b.item
ASOF LEFT JOIN (SELECT uid, t_start FROM sessions WHERE uid >= $lo AND uid < $hi) s
     ON s.uid = b.uid AND s.t_start <= b.t0;
