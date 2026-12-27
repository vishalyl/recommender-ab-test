-- name: totals
SELECT count(*) FILTER (kind = 'listen') AS listens, count(DISTINCT uid) FILTER (kind = 'listen') AS listeners,
       count(DISTINCT item) FILTER (kind = 'listen') AS tracks,
       avg(rec::INT) FILTER (kind = 'listen') AS rec_share,
       avg((pct < 50)::INT) FILTER (kind = 'listen') AS short_share,
       avg((pct < 50)::INT) FILTER (kind = 'listen' AND rec) AS short_share_rec,
       avg((pct < 50)::INT) FILTER (kind = 'listen' AND NOT rec) AS short_share_organic
FROM events;

-- name: months
-- Activity by 30-day block. More listeners each month is how the sample was drawn, not growth.
WITH m AS (
    SELECT day // 30 AS block, uid, count(*) AS active_days, sum(listens) AS listens, sum(rec_listens) AS rec,
           sum(new_tracks) AS new_tracks, sum(hours) AS hours
    FROM listener_day WHERE listens > 0 AND day < 300 GROUP BY ALL
)
SELECT block, count(*) AS listeners, sum(rec) / sum(listens) AS rec_share, sum(new_tracks) / sum(listens) AS first_play_share,
       median(active_days) AS active_days, median(hours) AS hours, median(listens) AS listens
FROM m GROUP BY block ORDER BY block;

-- name: sessions
SELECT count(*) AS sessions, median(listens) AS median_listens, median(seconds) / 60 AS median_minutes,
       quantile_cont(seconds, 0.9) / 60 AS p90_minutes,
       avg((rec_share = 0)::INT) AS all_organic, avg((rec_share = 1)::INT) AS all_recommended
FROM sessions;

-- name: cohorts
-- Share of each entry cohort active in every later 30-day block. Cohort 0 is left-censored: those listeners
-- were probably active before the log began. Later cohorts are flat because the sample keeps survivors.
WITH active AS (
    SELECT DISTINCT uid, day // 30 AS block FROM listener_day WHERE listens > 0 AND day < 300
), entry AS (SELECT uid, min(block) AS cohort FROM active GROUP BY uid),
sizes AS (SELECT cohort, block - cohort AS age, count(*) AS active_listeners FROM active JOIN entry USING (uid) GROUP BY 1, 2)
SELECT cohort, age, active_listeners,
       active_listeners / first_value(active_listeners) OVER (PARTITION BY cohort ORDER BY age) AS share
FROM sizes ORDER BY cohort, age;

-- name: alive_at_end
WITH l AS (SELECT uid, min(day) AS a, max(day) AS b FROM listener_day WHERE listens > 0 GROUP BY uid)
SELECT avg((b >= 270)::INT) AS active_last_block, avg((b >= 287)::INT) AS active_last_two_weeks FROM l;

-- name: return_curve
-- Song-level retention: share of first plays followed by a full listen on a later day, by days waited.
WITH f AS (SELECT rec, back_day - d0 AS wait FROM first_play JOIN
             (SELECT uid, min(day) AS start_day FROM listener_day GROUP BY uid) USING (uid)
           WHERE d0 BETWEEN 60 AND 269 AND d0 - start_day >= 60),
     n AS (SELECT rec, count(*) AS total FROM f GROUP BY rec),
     g AS (SELECT rec, wait, count(*) AS returns FROM f WHERE wait <= 30 GROUP BY ALL)
SELECT rec, wait, sum(returns) OVER (PARTITION BY rec ORDER BY wait) / total AS returned FROM g JOIN n USING (rec) ORDER BY ALL;

-- name: repeat_share
-- After 60 days in the log: how much listening is a track's first play, and what happens to first plays.
WITH l AS (SELECT uid, min(day) AS start_day FROM listener_day GROUP BY uid)
SELECT sum(new_tracks) / sum(listens) AS first_play_share,
       1 - sum(new_tracks) / sum(listens) AS replay_share
FROM listener_day JOIN l USING (uid) WHERE day - start_day >= 60 AND day BETWEEN 60 AND 299;

-- name: concentration
WITH r AS (SELECT listens, row_number() OVER (ORDER BY listens DESC) AS place, count(*) OVER () AS n,
                  sum(listens) OVER () AS total FROM item_first WHERE listens > 0)
SELECT sum(listens) FILTER (place <= n * 0.01) / any_value(total) AS top_1pct,
       sum(listens) FILTER (place <= n * 0.10) / any_value(total) AS top_10pct,
       avg((listens = 1)::INT) AS played_once FROM r;

-- name: own_concentration
WITH r AS (SELECT uid, listens, row_number() OVER (PARTITION BY uid ORDER BY listens DESC) AS place FROM first_play)
SELECT median(top) AS median_share_on_own_top_10 FROM (
    SELECT uid, sum(listens) FILTER (place <= 10) / sum(listens) AS top FROM r GROUP BY uid HAVING sum(listens) >= 100);
