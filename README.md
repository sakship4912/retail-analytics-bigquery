# Retail analytics on BigQuery

After a first visit to an online shop, will this visitor come back and buy within 30 days?

This project turns the public [Google Merchandise Store sample](https://support.google.com/analytics/answer/7586738) (August 2016 to August 2017) into a small data warehouse on BigQuery, trains a model on it, and serves the prediction from an API.

> **Status:** the code is written and tested on made-up visits. It has not been run on the real data yet, so there are no results below.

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

| Measure | Value |
| --- | --- |
| Visits loaded | not run yet |
| Data scanned by a one-week query, plain table | not run yet |
| Data scanned by the same query, partitioned table | not run yet |
| Saving | not run yet |

| Model, tested on May and June 2017 visitors | ROC AUC | Precision, top 5% | Recall, top 5% |
| --- | --- | --- | --- |
| Logistic regression | not run yet | | |
| Boosted tree | not run yet | | |

"Top 5%" means visitors who score above the cut-off that 5% of training visitors pass. Few visitors return to buy, so plain accuracy would look good even for a model that always says no.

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
