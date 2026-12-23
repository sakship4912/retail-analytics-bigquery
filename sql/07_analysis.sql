-- Three questions that join facts to dimensions.

-- 1. Top 10 products by revenue on weekends.
SELECT p.product_name, SUM(i.quantity) AS units, ROUND(SUM(i.revenue), 2) AS revenue
FROM shop.fct_order_items AS i
JOIN shop.dim_product AS p ON p.product_sku = i.product_sku
JOIN shop.dim_date AS d ON d.date_key = i.date_key
WHERE d.is_weekend
GROUP BY p.product_name
ORDER BY revenue DESC
LIMIT 10;

-- 2. Which first channel brings the visitors who go on to spend the most?
SELECT
  v.first_channel,
  COUNT(DISTINCT v.visitor_id) AS visitors,
  ROUND(SUM(s.revenue), 2) AS revenue,
  ROUND(SUM(s.revenue) / COUNT(DISTINCT v.visitor_id), 2) AS revenue_per_visitor
FROM shop.fct_sessions AS s
JOIN shop.dim_visitor AS v ON v.visitor_id = s.visitor_id
GROUP BY v.first_channel
ORDER BY revenue_per_visitor DESC;

-- 3. Conversion rate and revenue by month and device.
SELECT
  d.year,
  d.month,
  s.device,
  COUNT(*) AS visits,
  ROUND(100 * COUNTIF(s.orders > 0) / COUNT(*), 2) AS conversion_percent,
  ROUND(SUM(s.revenue), 2) AS revenue
FROM shop.fct_sessions AS s
JOIN shop.dim_date AS d ON d.date_key = s.date_key
GROUP BY d.year, d.month, s.device
ORDER BY d.year, d.month, s.device;
