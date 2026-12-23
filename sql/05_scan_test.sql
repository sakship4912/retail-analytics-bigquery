-- The same one-week query on a plain copy and on the partitioned table.
-- Days 358 to 364 are 24 to 30 July 2017.
-- scan_test.py runs all three statements and works out the saving.

-- 1. A plain copy: no partitions, no clusters.
CREATE OR REPLACE TABLE shop.fct_sessions_plain AS
SELECT * FROM shop.fct_sessions;

-- 2. BigQuery has to read every day.
SELECT channel, SUM(revenue) AS revenue
FROM shop.fct_sessions_plain
WHERE day_number BETWEEN 358 AND 364 AND country = 'United States'
GROUP BY channel
ORDER BY revenue DESC;

-- 3. BigQuery reads only the seven partitions it needs.
SELECT channel, SUM(revenue) AS revenue
FROM shop.fct_sessions
WHERE day_number BETWEEN 358 AND 364 AND country = 'United States'
GROUP BY channel
ORDER BY revenue DESC;
