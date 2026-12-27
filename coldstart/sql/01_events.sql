-- Compact copy of the log, kept in the file's order (listener, then time) so that later steps can read
-- a range of listeners cheaply. Day = 86,400-second block from the start of the log (time zone unknown).
CREATE OR REPLACE TABLE events AS
SELECT uid, "timestamp" AS t, ("timestamp" // 86400)::USMALLINT AS day, item_id AS item,
       (is_organic = 0) AS rec,                       -- dataset card: 0 algorithmic, 1 organic
       played_ratio_pct AS pct, track_length_seconds AS len, event_type AS kind
FROM read_parquet($source);
