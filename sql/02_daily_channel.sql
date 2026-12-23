-- REPORT: one row per day, channel and device. Looker Studio reads this table.
-- In a chart, calculate conversion rate as SUM(converting_visits) / SUM(visits).
-- Averaging a ready-made daily rate would give quiet days too much weight.
CREATE OR REPLACE TABLE shop.agg_daily_channel AS
SELECT
  visit_date,
  channel,
  device,
  COUNT(*) AS visits,
  COUNT(DISTINCT visitor_id) AS visitors,
  COUNTIF(orders > 0) AS converting_visits,
  SUM(orders) AS orders,
  SUM(revenue) AS revenue
FROM shop.fct_sessions
GROUP BY visit_date, channel, device;
