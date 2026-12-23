-- Build the star schema in the dataset `shop` from shop_raw.sessions.
CREATE SCHEMA IF NOT EXISTS shop OPTIONS (location = 'US');

-- FACT: one row per visit.
-- Google Analytics splits a visit that runs past midnight into two rows, one per
-- day, with the same visitor and visit id. GROUP BY joins the parts back together.
CREATE OR REPLACE TABLE shop.fct_sessions
PARTITION BY RANGE_BUCKET(day_number, GENERATE_ARRAY(1, 367, 1))
CLUSTER BY country, device
AS
SELECT
  CONCAT(visitor_id, '-', CAST(visit_id AS STRING)) AS session_id,
  visitor_id,
  MIN(day_number) AS day_number,
  MIN(date_key) AS date_key,
  MIN(visit_date) AS visit_date,
  MIN(started_at) AS started_at,
  MIN(visit_number) AS visit_number,
  IFNULL(MIN(channel), '(Other)') AS channel,
  IFNULL(MIN(device), 'unknown') AS device,
  IFNULL(MIN(operating_system), 'unknown') AS operating_system,
  IFNULL(MIN(country), 'unknown') AS country,
  SUM(pageviews) AS pageviews,
  SUM(seconds_on_site) AS seconds_on_site,
  MIN(bounced) AS bounced,
  SUM(product_views) AS product_views,
  SUM(add_to_carts) AS add_to_carts,
  SUM(checkout_steps) AS checkout_steps,
  SUM(orders) AS orders,
  SUM(revenue_micros) / 1000000 AS revenue
FROM shop_raw.sessions
GROUP BY session_id, visitor_id;

-- FACT: one row per product in one order.
-- Revenue is stored in millionths of a dollar, so divide by one million.
CREATE OR REPLACE TABLE shop.fct_order_items
PARTITION BY RANGE_BUCKET(day_number, GENERATE_ARRAY(1, 367, 1))
AS
SELECT
  item.order_id,
  IFNULL(item.product_sku, 'unknown') AS product_sku,
  MIN(CONCAT(s.visitor_id, '-', CAST(s.visit_id AS STRING))) AS session_id,
  MIN(s.visitor_id) AS visitor_id,
  MIN(s.day_number) AS day_number,
  MIN(s.date_key) AS date_key,
  SUM(item.quantity) AS quantity,
  SUM(item.revenue_micros) / 1000000 AS revenue
FROM shop_raw.sessions AS s, UNNEST(s.order_items) AS item
GROUP BY order_id, product_sku;

-- DIMENSION: one row per product. A product can be renamed, so keep its latest name.
CREATE OR REPLACE TABLE shop.dim_product AS
SELECT
  IFNULL(item.product_sku, 'unknown') AS product_sku,
  item.product_name,
  item.product_category
FROM shop_raw.sessions AS s, UNNEST(s.order_items) AS item
WHERE TRUE
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY IFNULL(item.product_sku, 'unknown')
  ORDER BY s.started_at DESC, item.product_name, item.product_category
) = 1;

-- DIMENSION: one row per visitor, described by the first visit we can see.
CREATE OR REPLACE TABLE shop.dim_visitor AS
SELECT
  visitor_id,
  visit_date AS first_visit_date,
  channel AS first_channel,
  device AS first_device,
  country AS first_country,
  COUNT(*) OVER (PARTITION BY visitor_id) AS visits,
  SUM(orders) OVER (PARTITION BY visitor_id) AS orders,
  SUM(revenue) OVER (PARTITION BY visitor_id) AS revenue
FROM shop.fct_sessions
WHERE TRUE
QUALIFY ROW_NUMBER() OVER (PARTITION BY visitor_id ORDER BY started_at, session_id) = 1;

-- DIMENSION: one row per calendar day.
CREATE OR REPLACE TABLE shop.dim_date AS
SELECT
  CAST(FORMAT_DATE('%Y%m%d', day) AS INT64) AS date_key,
  DATE_DIFF(day, DATE '2016-08-01', DAY) + 1 AS day_number,
  day AS calendar_date,
  EXTRACT(YEAR FROM day) AS year,
  EXTRACT(QUARTER FROM day) AS quarter,
  EXTRACT(MONTH FROM day) AS month,
  FORMAT_DATE('%A', day) AS day_name,
  EXTRACT(DAYOFWEEK FROM day) IN (1, 7) AS is_weekend
FROM UNNEST(GENERATE_DATE_ARRAY('2016-08-01', '2017-08-01')) AS day;

-- QUALITY CHECKS: the run stops at the first one that fails.
ASSERT (SELECT COUNT(*) FROM shop.fct_sessions) > 0
  AS 'fct_sessions is empty';

ASSERT NOT EXISTS (
  SELECT session_id FROM shop.fct_sessions GROUP BY session_id HAVING COUNT(*) > 1
) AS 'fct_sessions has duplicate visits';

ASSERT NOT EXISTS (
  SELECT product_sku FROM shop.dim_product GROUP BY product_sku HAVING COUNT(*) > 1
) AS 'dim_product has duplicate products';

ASSERT NOT EXISTS (
  SELECT 1
  FROM shop.fct_order_items AS i
  LEFT JOIN shop.dim_product AS p ON p.product_sku = i.product_sku
  WHERE p.product_sku IS NULL
) AS 'an order item has no matching product';
