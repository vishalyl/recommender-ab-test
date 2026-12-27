-- One row per listener and active day, with first plays and returns counted on the day they happen.
CREATE OR REPLACE TABLE listener_day AS
WITH plays AS (
    SELECT uid, day, count(*) FILTER (kind = 'listen') AS listens,
           count(*) FILTER (kind = 'listen' AND rec) AS rec_listens,
           count(*) FILTER (kind = 'listen' AND pct < 50) AS short_listens,
           coalesce(sum(least(pct, 100) / 100.0 * len) FILTER (kind = 'listen'), 0) / 3600 AS hours,
           count(*) FILTER (kind = 'dislike') AS dislikes,
           count(*) FILTER (kind = 'like') AS likes
    FROM events GROUP BY uid, day
), firsts AS (
    SELECT uid, d0 AS day, count(*) AS new_tracks FROM first_play GROUP BY ALL
)
SELECT p.uid, p.day, listens::UINTEGER AS listens, rec_listens::UINTEGER AS rec_listens,
       short_listens::UINTEGER AS short_listens, hours::FLOAT AS hours, dislikes::USMALLINT AS dislikes,
       likes::USMALLINT AS likes, coalesce(new_tracks, 0)::UINTEGER AS new_tracks
FROM plays p LEFT JOIN firsts USING (uid, day);
