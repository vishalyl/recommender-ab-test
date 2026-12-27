-- name: population
-- Who would enter a test starting on day $start: 60 days in the log and active in the 28 days before.
SELECT uid FROM listener_day GROUP BY uid
HAVING min(day) <= $start - 60 AND count(*) FILTER (day BETWEEN $start - 28 AND $start - 1) > 0 ORDER BY uid;

-- name: daily
SELECT uid, day, listens, short_listens, hours, dislikes FROM listener_day
WHERE day >= $start AND day < $start + $length AND listens + dislikes > 0;

-- name: kept
-- Kept discoveries: tracks first played inside the window, counted on the day of the first return.
SELECT uid, back_day AS day, count(*) AS kept FROM first_play
WHERE d0 >= $start AND back_day < $start + $length GROUP BY ALL;
