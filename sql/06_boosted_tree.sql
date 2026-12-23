-- A boosted tree on the same visitors, to compare with the logistic regression.
-- Kept apart from 04 because BigQuery trains trees on Vertex AI, which may ask for
-- a billing account. If this file fails, everything else still works.
CREATE OR REPLACE MODEL shop.return_buyer_tree
OPTIONS (
  model_type = 'BOOSTED_TREE_CLASSIFIER',
  input_label_cols = ['returned_to_buy'],
  data_split_method = 'NO_SPLIT',
  max_iterations = 50,
  max_tree_depth = 4,
  learn_rate = 0.1,
  subsample = 0.8
) AS
SELECT * EXCEPT (visitor_id, visit_date, split)
FROM shop.visitor_features
WHERE split = 'train';

CREATE OR REPLACE TABLE shop.scored_tree AS
SELECT
  visitor_id,
  split,
  returned_to_buy,
  (SELECT prob FROM UNNEST(predicted_returned_to_buy_probs) WHERE label = 1) AS probability
FROM ML.PREDICT(MODEL shop.return_buyer_tree, TABLE shop.visitor_features);

-- Same measures as in 04, added below the logistic regression's row.
CREATE OR REPLACE TABLE shop.model_scores AS
WITH cutoff AS (
  SELECT APPROX_QUANTILES(probability, 100)[OFFSET(95)] AS threshold
  FROM shop.scored_tree
  WHERE split = 'train'
),
test AS (
  SELECT s.returned_to_buy, s.probability >= c.threshold AS flagged, c.threshold
  FROM shop.scored_tree AS s CROSS JOIN cutoff AS c
  WHERE s.split = 'test'
)
SELECT * FROM shop.model_scores WHERE model = 'logistic regression'
UNION ALL
SELECT
  'boosted tree' AS model,
  (SELECT roc_auc FROM ML.EVALUATE(
    MODEL shop.return_buyer_tree,
    (SELECT * FROM shop.visitor_features WHERE split = 'test'))) AS roc_auc,
  SAFE_DIVIDE(COUNTIF(flagged AND returned_to_buy = 1), COUNTIF(flagged)) AS precision_top5,
  SAFE_DIVIDE(COUNTIF(flagged AND returned_to_buy = 1), SUM(returned_to_buy)) AS recall_top5,
  AVG(returned_to_buy) AS buyer_rate,
  COUNT(*) AS test_visitors,
  ANY_VALUE(threshold) AS threshold
FROM test;
