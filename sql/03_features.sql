-- One row per new visitor: what they did on their first visit, and whether they
-- bought on a LATER visit within 30 days.
--
-- Every input comes from the first visit only, so the answer cannot leak in.
-- Visitors after 30 June 2017 are left out: the data ends on 1 August 2017, so
-- we could not watch all of them for a full 30 days.
CREATE OR REPLACE TABLE shop.visitor_features AS
WITH first_visits AS (
  SELECT *
  FROM shop.fct_sessions
  -- visit_number = 1 drops people whose real first visit was before the data starts.
  WHERE visit_number = 1 AND date_key <= 20170630
  QUALIFY ROW_NUMBER() OVER (PARTITION BY visitor_id ORDER BY started_at, session_id) = 1
),
top_countries AS (
  -- Chosen from training visitors only. All other countries become 'Other'.
  SELECT country
  FROM first_visits
  WHERE date_key < 20170501
  GROUP BY country
  ORDER BY COUNT(*) DESC, country
  LIMIT 20
),
later_buyers AS (
  SELECT DISTINCT f.visitor_id
  FROM first_visits AS f
  JOIN shop.fct_sessions AS later ON later.visitor_id = f.visitor_id
  WHERE later.orders > 0
    AND later.session_id != f.session_id
    AND later.started_at > f.started_at
    AND later.started_at <= TIMESTAMP_ADD(f.started_at, INTERVAL 30 DAY)
)
SELECT
  f.visitor_id,
  f.visit_date,
  IF(f.date_key < 20170501, 'train', 'test') AS split,
  -- LN(1 + x) stops a few very long visits from dominating the model.
  LN(1 + f.pageviews) AS log_pageviews,
  LN(1 + f.seconds_on_site) AS log_seconds_on_site,
  LN(1 + f.product_views) AS log_product_views,
  LN(1 + f.add_to_carts) AS log_add_to_carts,
  IF(f.checkout_steps > 0, 1, 0) AS reached_checkout,
  IF(f.orders > 0, 1, 0) AS bought_first_visit,
  f.channel,
  f.device,
  f.operating_system,
  IF(t.country IS NULL, 'Other', f.country) AS country,
  IF(b.visitor_id IS NULL, 0, 1) AS returned_to_buy
FROM first_visits AS f
LEFT JOIN top_countries AS t ON t.country = f.country
LEFT JOIN later_buyers AS b ON b.visitor_id = f.visitor_id;

ASSERT NOT EXISTS (
  SELECT visitor_id FROM shop.visitor_features GROUP BY visitor_id HAVING COUNT(*) > 1
) AS 'visitor_features has duplicate visitors';

ASSERT (
  SELECT COUNT(DISTINCT CONCAT(split, CAST(returned_to_buy AS STRING))) FROM shop.visitor_features
) = 4 AS 'train and test must both contain buyers and non-buyers';
