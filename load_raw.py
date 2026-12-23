"""Copy the Google Merchandise Store sample into shop_raw.sessions, one day at a time.

Every day is written to its own partition with WRITE_TRUNCATE, so running a day
again replaces it instead of adding to it.

    python load_raw.py --project MY_PROJECT --start 2017-07-26 --end 2017-08-01
    python load_raw.py --project MY_PROJECT          # the full year, 366 days
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from google.cloud import bigquery

SOURCE = "bigquery-public-data.google_analytics_sample"
FIRST_DAY = date(2016, 8, 1)
LAST_DAY = date(2017, 8, 1)

# The table is partitioned on day_number (1 August 2016 is day 1, 1 August 2017 is
# day 366) and not on a DATE column. The free BigQuery sandbox deletes DATE partitions that are
# more than 60 days old, which would be all of this data. Integer partitions
# have no expiry of their own, and queries skip them in the same way. date_key, such
# as 20170801, would not work: BigQuery counts the unused numbers between the days
# too, and allows at most 10,000 partitions.
CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS `{table}` (
  day_number INT64,
  date_key INT64,
  visit_date DATE,
  visitor_id STRING,
  visit_id INT64,
  visit_number INT64,
  started_at TIMESTAMP,
  channel STRING,
  traffic_source STRING,
  medium STRING,
  device STRING,
  operating_system STRING,
  country STRING,
  pageviews INT64,
  seconds_on_site INT64,
  bounced INT64,
  orders INT64,
  revenue_micros INT64,
  product_views INT64,
  add_to_carts INT64,
  checkout_steps INT64,
  order_items ARRAY<STRUCT<
    order_id STRING,
    product_sku STRING,
    product_name STRING,
    product_category STRING,
    quantity INT64,
    revenue_micros INT64
  >>
)
PARTITION BY RANGE_BUCKET(day_number, GENERATE_ARRAY(1, 367, 1))
"""

# In Google Analytics, action_type 2 is a product page view, 3 is add to cart,
# 5 is a checkout step and 6 is a completed purchase.
SELECT_DAY = """
SELECT
  {day_number} AS day_number,
  CAST(date AS INT64) AS date_key,
  PARSE_DATE('%Y%m%d', date) AS visit_date,
  fullVisitorId AS visitor_id,
  visitId AS visit_id,
  visitNumber AS visit_number,
  TIMESTAMP_SECONDS(visitStartTime) AS started_at,
  channelGrouping AS channel,
  trafficSource.source AS traffic_source,
  trafficSource.medium AS medium,
  device.deviceCategory AS device,
  device.operatingSystem AS operating_system,
  geoNetwork.country AS country,
  IFNULL(totals.pageviews, 0) AS pageviews,
  IFNULL(totals.timeOnSite, 0) AS seconds_on_site,
  IFNULL(totals.bounces, 0) AS bounced,
  IFNULL(totals.transactions, 0) AS orders,
  IFNULL(totals.transactionRevenue, 0) AS revenue_micros,
  (SELECT COUNTIF(h.eCommerceAction.action_type = '2') FROM UNNEST(hits) AS h) AS product_views,
  (SELECT COUNTIF(h.eCommerceAction.action_type = '3') FROM UNNEST(hits) AS h) AS add_to_carts,
  (SELECT COUNTIF(h.eCommerceAction.action_type = '5') FROM UNNEST(hits) AS h) AS checkout_steps,
  ARRAY(
    SELECT AS STRUCT
      h.transaction.transactionId AS order_id,
      p.productSKU AS product_sku,
      p.v2ProductName AS product_name,
      p.v2ProductCategory AS product_category,
      p.productQuantity AS quantity,
      p.productRevenue AS revenue_micros
    FROM UNNEST(hits) AS h, UNNEST(h.product) AS p
    WHERE h.eCommerceAction.action_type = '6'
      AND h.transaction.transactionId IS NOT NULL
      AND p.productRevenue IS NOT NULL
  ) AS order_items
FROM `{source}.ga_sessions_{day}`
"""


def days_between(start, end):
    return [start + timedelta(days=n) for n in range((end - start).days + 1)]


def day_number(day):
    return (day - FIRST_DAY).days + 1


def load_day(client, table, source, day):
    """Replace one day's partition with a fresh copy from the public dataset."""
    key = day.strftime("%Y%m%d")
    number = day_number(day)
    config = bigquery.QueryJobConfig(
        destination=f"{table}${number}",
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )
    sql = SELECT_DAY.format(source=source, day=key, day_number=number)
    client.query(sql, job_config=config).result()
    return key


def table_size(client, table):
    """Return (visits, days) in the raw table."""
    sql = f"SELECT COUNT(*) AS visits, COUNT(DISTINCT date_key) AS days FROM `{table}`"
    row = next(iter(client.query(sql).result()))
    return row.visits, row.days


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--start", type=date.fromisoformat, default=FIRST_DAY)
    parser.add_argument("--end", type=date.fromisoformat, default=LAST_DAY)
    parser.add_argument("--source", default=SOURCE)
    parser.add_argument("--workers", type=int, default=4, help="days to load at once")
    args = parser.parse_args()
    if not FIRST_DAY <= args.start <= args.end <= LAST_DAY:
        parser.error(f"dates must run from {FIRST_DAY} to {LAST_DAY}")

    client = bigquery.Client(project=args.project, location="US")
    client.create_dataset("shop_raw", exists_ok=True)
    table = f"{args.project}.shop_raw.sessions"
    client.query(CREATE_TABLE.format(table=table)).result()

    days = days_between(args.start, args.end)
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = [pool.submit(load_day, client, table, args.source, day) for day in days]
        for done, job in enumerate(jobs, 1):
            print(f"{done}/{len(days)} loaded {job.result()}", flush=True)

    visits, loaded = table_size(client, table)
    print(f"shop_raw.sessions now holds {visits:,} visits over {loaded} days")


if __name__ == "__main__":
    main()
