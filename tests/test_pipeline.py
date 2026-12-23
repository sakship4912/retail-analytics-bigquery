"""Run the loader and the SQL on a handful of made-up visits with known answers.

Needs the open source BigQuery emulator (github.com/goccy/bigquery-emulator):

    bigquery-emulator --project=test --port=9050
    BIGQUERY_EMULATOR_HOST=http://localhost:9050 pytest

Start a fresh emulator for each run.

It has no machine learning and no real partitions. So sql/04, sql/06, the scan test
and loading a day twice can only be checked on BigQuery itself, by run_all.sh.
"""

import os
import re
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from google.auth.credentials import AnonymousCredentials
from google.cloud import bigquery

import load_raw

pytestmark = pytest.mark.skipif(
    "BIGQUERY_EMULATOR_HOST" not in os.environ, reason="needs the BigQuery emulator"
)
SQL = Path(__file__).parent.parent / "sql"
TABLE = "test.shop_raw.sessions"


def hit(action="0", order=None, items=()):
    products = ", ".join(
        f"STRUCT('{sku}' AS productSKU, '{name}' AS v2ProductName, 'Home/Apparel' AS v2ProductCategory, "
        f"{n} AS productQuantity, {dollars * 1_000_000} AS productRevenue)"
        for sku, name, n, dollars in items
    ) or ("STRUCT('X' AS productSKU, 'X' AS v2ProductName, 'X' AS v2ProductCategory, "
          "CAST(NULL AS INT64) AS productQuantity, CAST(NULL AS INT64) AS productRevenue)")
    order_sql = f"'{order}'" if order else "CAST(NULL AS STRING)"
    return (f"STRUCT(STRUCT('{action}' AS action_type) AS eCommerceAction, "
            f"STRUCT({order_sql} AS transactionId) AS transaction, [{products}] AS product)")


def visit(visitor, day, number=1, visit_id=None, hour=12, pages=5, order=None, items=(),
          country="India", actions=()):
    started = int(datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc).timestamp())
    hits = [hit()] + [hit(a) for a in actions] + ([hit("6", order, items)] if order else [])
    dollars = sum(item[3] for item in items)
    return f"""SELECT '{day:%Y%m%d}' AS date, '{visitor}' AS fullVisitorId,
      {visit_id or started} AS visitId, {number} AS visitNumber, {started} AS visitStartTime,
      'Direct' AS channelGrouping, STRUCT('(direct)' AS source, '(none)' AS medium) AS trafficSource,
      STRUCT('desktop' AS deviceCategory, 'Windows' AS operatingSystem) AS device,
      STRUCT('{country}' AS country) AS geoNetwork,
      STRUCT({pages} AS pageviews, 60 AS timeOnSite, CAST(NULL AS INT64) AS bounces,
        {1 if order else 'CAST(NULL AS INT64)'} AS transactions,
        {dollars * 1_000_000 if order else 'CAST(NULL AS INT64)'} AS transactionRevenue) AS totals,
      [{', '.join(hits)}] AS hits"""


MUG, CAP = ("SKU1", "Mug", 1, 10), ("SKU2", "Cap", 2, 30)
VISITS = [
    # In training: ann comes back and buys after 10 days, dan never does.
    visit("ann", date(2017, 4, 10), actions=("2", "2", "3", "5")),
    visit("ann", date(2017, 4, 20), 2, order="T1", items=[MUG, CAP]),
    visit("dan", date(2017, 4, 11)),
    # One visit that ran past midnight, so it is stored as two rows.
    visit("eve", date(2017, 4, 12), visit_id=777, hour=23, pages=3),
    visit("eve", date(2017, 4, 13), visit_id=777, hour=0, pages=4),
    # Buys on the first visit only, with the same mug on two lines of one order.
    visit("hal", date(2017, 4, 14), order="T2", items=[MUG, MUG], country="France"),
    # In the test set: ben buys after 41 days, which is too late. cat makes it.
    visit("ben", date(2017, 5, 5)),
    visit("ben", date(2017, 6, 15), 2, order="T3", items=[CAP]),
    visit("cat", date(2017, 5, 10)),
    visit("cat", date(2017, 5, 20), 2, order="T4", items=[("SKU1", "Big mug", 1, 12)]),
    # Left out: fay was already a visitor, and gus came too late to watch for 30 days.
    visit("fay", date(2017, 5, 11), 3),
    visit("gus", date(2017, 7, 15)),
]


@pytest.fixture(scope="module")
def client():
    client = bigquery.Client("test", credentials=AnonymousCredentials(), location="US")
    for name in ("shop", "shop_raw", "ga_sample"):
        client.delete_dataset(name, delete_contents=True, not_found_ok=True)
        client.create_dataset(name)
    by_day = {}
    for sql in VISITS:
        by_day.setdefault(sql[8:16], []).append(sql)
    for day, rows in by_day.items():
        client.query(f"CREATE TABLE ga_sample.ga_sessions_{day} AS " + " UNION ALL ".join(rows)).result()
    client.query(load_raw.CREATE_TABLE.format(table=TABLE)).result()
    client.days = [datetime.strptime(d, "%Y%m%d").date() for d in by_day]
    for day in client.days:
        load_raw.load_day(client, TABLE, "test.ga_sample", day)
        # The emulator saves a partition as a separate table, so add it by hand.
        client.query(f"INSERT INTO `{TABLE}` SELECT * FROM `{TABLE}${load_raw.day_number(day)}`").result()
    for name in ("01_facts_and_dimensions", "02_daily_channel", "03_features"):
        client.query((SQL / f"{name}.sql").read_text()).result()
    return client


def rows(client, sql):
    return [tuple(row.values()) for row in client.query(sql).result()]


def test_raw_keeps_every_row(client):
    assert load_raw.table_size(client, TABLE) == (len(VISITS), len(client.days))


def test_visit_past_midnight_becomes_one_row(client):
    assert rows(client, "SELECT date_key, pageviews FROM shop.fct_sessions WHERE visitor_id = 'eve'") == [(20170412, 7)]
    assert rows(client, "SELECT COUNT(*) FROM shop.fct_sessions") == [(len(VISITS) - 1,)]


def test_shop_actions_are_counted(client):
    sql = "SELECT product_views, add_to_carts, checkout_steps FROM shop.fct_sessions WHERE visitor_id = 'ann' AND visit_number = 1"
    assert rows(client, sql) == [(2, 1, 1)]


def test_order_items_are_one_row_per_product_and_order(client):
    sql = "SELECT order_id, product_sku FROM shop.fct_order_items ORDER BY 1, 2"
    assert rows(client, sql) == [
        ("T1", "SKU1"), ("T1", "SKU2"), ("T2", "SKU1"), ("T3", "SKU2"), ("T4", "SKU1"),
    ]


# T2 is left out of the sums below. The emulator has a bug when it adds up numbers
# from inside a stored list: 1 + 1 comes out as 11.
def test_order_item_amounts(client):
    sql = "SELECT order_id, quantity, revenue FROM shop.fct_order_items WHERE order_id != 'T2' ORDER BY 1, 2"
    assert rows(client, sql) == [("T1", 1, 10), ("T1", 2, 30), ("T3", 2, 30), ("T4", 1, 12)]


def test_item_and_visit_revenue_agree(client):
    assert rows(client, "SELECT SUM(revenue) FROM shop.fct_order_items WHERE order_id != 'T2'") == [(82,)]
    assert rows(client, "SELECT SUM(revenue) FROM shop.fct_sessions WHERE visitor_id != 'hal'") == [(82,)]
    assert rows(client, "SELECT SUM(revenue), SUM(visits), SUM(converting_visits) FROM shop.agg_daily_channel") == [(102, len(VISITS) - 1, 4)]


def test_dimensions(client):
    assert rows(client, "SELECT product_name FROM shop.dim_product WHERE product_sku = 'SKU1'") == [("Big mug",)]
    assert rows(client, "SELECT visits, orders, revenue FROM shop.dim_visitor WHERE visitor_id = 'ann'") == [(2, 1, 40)]
    assert rows(client, "SELECT COUNT(*), COUNTIF(is_weekend) FROM shop.dim_date") == [(366, 104)]


def test_who_counts_as_a_returning_buyer(client):
    sql = "SELECT visitor_id, split, returned_to_buy, bought_first_visit FROM shop.visitor_features ORDER BY 1"
    assert rows(client, sql) == [
        ("ann", "train", 1, 0), ("ben", "test", 0, 0), ("cat", "test", 1, 0),
        ("dan", "train", 0, 0), ("eve", "train", 0, 0), ("hal", "train", 0, 1),
    ]


def test_analysis_queries_run(client):
    for sql in (SQL / "07_analysis.sql").read_text().split(";"):
        if sql.strip():
            client.query(sql).result()


@pytest.mark.parametrize("name", ["01_facts_and_dimensions", "03_features"])
def test_quality_checks_hold(client, name):
    # The emulator reads ASSERT but never stops on it, so run each check as a query.
    checks = re.findall(r"^ASSERT (.*?)\s+AS '[^']*';", (SQL / f"{name}.sql").read_text(), re.S | re.M)
    assert len(checks) == {"01_facts_and_dimensions": 4, "03_features": 2}[name]
    for check in checks:
        assert rows(client, f"SELECT {check}") == [(True,)], check
