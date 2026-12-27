-- One row per listener for a 60-day window. Listeners need 60 earlier days, so that a first play means something.
WITH days AS (
    SELECT uid, count(*) AS active_days, sum(listens) AS listens, sum(hours) AS hours,
           sum(rec_listens) / sum(listens) AS rec_share, sum(new_tracks) / sum(listens) AS first_play_share,
           sum(short_listens) / sum(listens) AS short_share
    FROM listener_day WHERE listens > 0 AND day BETWEEN $start AND $start + 59 GROUP BY uid
), own AS (
    SELECT uid, item, count(*) AS n, row_number() OVER (PARTITION BY uid ORDER BY count(*) DESC, item) AS place
    FROM events WHERE kind = 'listen' AND day BETWEEN $start AND $start + 59 GROUP BY uid, item
), top AS (SELECT uid, sum(n) FILTER (place <= 10) / sum(n) AS top10_share FROM own GROUP BY uid),
seen AS (SELECT uid, min(day) AS start_day FROM listener_day GROUP BY uid)
SELECT d.uid, active_days, hours * 60 / active_days AS minutes_per_day, 1 - rec_share AS organic_share,
       first_play_share, short_share, top10_share, listens
FROM days d JOIN top USING (uid) JOIN seen USING (uid)
WHERE start_day <= $start - 60 AND listens >= 50 ORDER BY d.uid;
