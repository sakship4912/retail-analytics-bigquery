-- Logistic regression: train on visitors before May 2017, test on May and June.
CREATE OR REPLACE MODEL shop.return_buyer_logreg
OPTIONS (
  model_type = 'LOGISTIC_REG',
  input_label_cols = ['returned_to_buy'],
  data_split_method = 'NO_SPLIT'  -- we already split by date
) AS
SELECT * EXCEPT (visitor_id, visit_date, split)
FROM shop.visitor_features
WHERE split = 'train';

-- Score everyone once and keep the probabilities.
CREATE OR REPLACE TABLE shop.scored_logreg AS
SELECT
  visitor_id,
  split,
  returned_to_buy,
  (SELECT prob FROM UNNEST(predicted_returned_to_buy_probs) WHERE label = 1) AS probability
FROM ML.PREDICT(MODEL shop.return_buyer_logreg, TABLE shop.visitor_features);

-- Few visitors come back to buy, so a model that always says "no" would look very
-- accurate and be useless. Instead we ask: if the shop contacted the 5% of visitors with the
-- highest scores, how many would be buyers (precision), and what share of all
-- buyers would we reach (recall)? The cut-off comes from the training visitors.
CREATE OR REPLACE TABLE shop.model_scores AS
WITH cutoff AS (
  SELECT APPROX_QUANTILES(probability, 100)[OFFSET(95)] AS threshold
  FROM shop.scored_logreg
  WHERE split = 'train'
),
test AS (
  SELECT s.returned_to_buy, s.probability >= c.threshold AS flagged, c.threshold
  FROM shop.scored_logreg AS s CROSS JOIN cutoff AS c
  WHERE s.split = 'test'
)
SELECT
  'logistic regression' AS model,
  (SELECT roc_auc FROM ML.EVALUATE(
    MODEL shop.return_buyer_logreg,
    (SELECT * FROM shop.visitor_features WHERE split = 'test'))) AS roc_auc,
  SAFE_DIVIDE(COUNTIF(flagged AND returned_to_buy = 1), COUNTIF(flagged)) AS precision_top5,
  SAFE_DIVIDE(COUNTIF(flagged AND returned_to_buy = 1), SUM(returned_to_buy)) AS recall_top5,
  AVG(returned_to_buy) AS buyer_rate,
  COUNT(*) AS test_visitors,
  ANY_VALUE(threshold) AS threshold
FROM test;
