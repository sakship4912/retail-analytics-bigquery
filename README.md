# Retail analytics on BigQuery

After a first visit to an online shop, will this visitor come back and buy within 30 days?

This project turns the public [Google Merchandise Store sample](https://support.google.com/analytics/answer/7586738) (August 2016 to August 2017) into a small data warehouse on BigQuery, trains a model on it, and serves the prediction from an API.

**Result:** the model ranks returning buyers with a ROC AUC of 0.91 on visitors it had never seen. The 6% it scored highest include 56% of everyone who came back to buy.

## How it fits together

```mermaid
flowchart LR
  A[Public store data<br>366 daily tables] -->|load_raw.py| B[shop_raw.sessions]
  B --> C[fct_sessions]
  B --> D[fct_order_items]
  B --> E[dim_product]
  C --> F[dim_visitor]
  C --> G[agg_daily_channel]
  C --> H[visitor_features]
  H --> I[Logistic regression]
  H --> J[Boosted tree]
  I -->|export_model.py| K[API]
  G --> L[Looker Studio]
```

| Table | One row is |
| --- | --- |
| `fct_sessions` | One visit |
| `fct_order_items` | One product in one order |
| `dim_product` | One product |
| `dim_visitor` | One visitor |
| `dim_date` | One calendar day |
| `agg_daily_channel` | One day, channel and device |

## Results

From a run on BigQuery on 23 December 2026.

| Measure | Value |
| --- | --- |
| Visit rows loaded, 366 days | 903,653 |
| Data scanned by a one-week query, plain table | 35.7 MB |
| Data scanned by the same query, partitioned table | 0.66 MB |
| Saving | 98.1% |

The saving comes mostly from partitioning: the query needs 7 of the 366 days, which is 1.9% of them.

| Model, tested on 96,133 new visitors from May and June 2017 | ROC AUC | Precision, top scores | Recall, top scores |
| --- | --- | --- | --- |
| Logistic regression | 0.914 | 7.1% | 55.9% |
| Boosted tree | 0.912 | 7.0% | 54.1% |

"Top scores" are visitors above the cut-off that the top 5% of training visitors pass. About 6% of the test visitors passed it with the logistic regression.

Only 0.76% of the test visitors came back to buy, so plain accuracy would look good even for a model that always says no. A precision of 7.1% is low in itself, but about 9 times better than picking visitors at random.

The API uses the logistic regression. It scores as well as the boosted tree and is much easier to explain.

## Design choices

- **Integer partitions.** Tables are partitioned on `day_number`, where 1 August 2016 is day 1. The free BigQuery sandbox deletes date partitions older than 60 days, which would be all of this data. Integer partitions do not expire, and queries skip them in the same way.
- **Safe to re-run.** Each day replaces its own partition, so loading a day twice does not duplicate it.
- **Visits past midnight.** Google Analytics stores them as two rows. `fct_sessions` joins them into one.
- **No leaks.** The model sees only the first visit. It trains on visitors before May 2017 and is tested on May and June. Later visitors are left out because the data ends before their 30 days are up.
- **An API with no database behind it.** A logistic regression is a list of weights, so `export_model.py` saves them to a file after checking that they give the same scores as BigQuery. Strangers using the public link can't run up a BigQuery bill.

## Run it

Follow [docs/run_on_google_cloud.md](docs/run_on_google_cloud.md). No billing account is needed for the warehouse and the logistic regression.

Tests:

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The pipeline tests need the open source [BigQuery emulator](https://github.com/goccy/bigquery-emulator) and are skipped without it. See [tests/test_pipeline.py](tests/test_pipeline.py).

## What I would improve

- Leave a 30-day gap between training and test visitors. Visitors from late April are judged partly on what they did in May.
- Load new days on a schedule instead of by hand.
- Retrain and check the scores every month, because buying habits change with the season.
