-- Track tables, one eighth of the tracks at a time ($part of 8) so that nothing spills to disk.
-- first_day: the first time anybody in the log touched the track.
INSERT INTO item_first
SELECT item, min(day), count(DISTINCT uid) FILTER (kind = 'listen'), count(*) FILTER (kind = 'listen')
FROM events WHERE item % 8 = $part GROUP BY item;

-- Weekly popularity, read later as a trailing four-week window.
INSERT INTO item_week
SELECT item, day // 7, count(*), count(DISTINCT uid), avg((NOT rec)::INT)
FROM events WHERE kind = 'listen' AND item % 8 = $part GROUP BY ALL;
