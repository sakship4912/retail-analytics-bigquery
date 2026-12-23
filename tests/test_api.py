import json
import math
import re
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import main
from api.scoring import CATEGORIES, FALLBACKS, NUMBERS, probability
from export_model import biggest_difference, build_model
from load_raw import CREATE_TABLE, FIRST_DAY, LAST_DAY, day_number
from scan_test import saving_percent

VISIT = {
    "pageviews": 14, "seconds_on_site": 620, "product_views": 4, "add_to_carts": 1,
    "channel": "Referral", "device": "desktop", "operating_system": "Macintosh",
    "country": "United States",
}
# Made-up weights, only for these tests.
WEIGHT_ROWS = [
    {"processed_input": "__INTERCEPT__", "weight": -5.0, "category_weights": []},
    *({"processed_input": n, "weight": 0.5, "category_weights": []} for n in NUMBERS),
    {"processed_input": "channel", "weight": None, "category_weights": [
        {"category": "Referral", "weight": 0.7}, {"category": "(Other)", "weight": -0.4}]},
    {"processed_input": "device", "weight": None, "category_weights": [{"category": "desktop", "weight": 0.3}]},
    {"processed_input": "operating_system", "weight": None, "category_weights": [
        {"category": "Macintosh", "weight": 0.2}, {"category": "(not set)", "weight": -0.3}]},
    {"processed_input": "country", "weight": None, "category_weights": [
        {"category": "United States", "weight": 0.4}, {"category": "Other", "weight": -0.6}]},
]


@pytest.fixture
def client(monkeypatch):
    model = build_model(WEIGHT_ROWS, threshold=0.2)
    monkeypatch.setattr(main, "model", json.loads(json.dumps(model)))
    return TestClient(main.app)


def test_predict_matches_the_sum_done_by_hand(client):
    logs = sum(math.log(1 + x) for x in (14, 620, 4, 1))
    expected = 1 / (1 + math.exp(-(-5 + 0.5 * logs + 0.7 + 0.3 + 0.2 + 0.4)))
    body = client.post("/predict", json=VISIT).json()
    assert body["probability"] == pytest.approx(expected, abs=1e-6)
    assert body["top_5_percent"] is True


@pytest.mark.parametrize("name, fallback", FALLBACKS.items())
def test_unfamiliar_value_uses_the_fallback(client, name, fallback):
    def score(value):
        return client.post("/predict", json=VISIT | {name: value}).json()["probability"]
    assert score("never seen before") == score(fallback) < score(VISIT[name])


def test_the_real_model_gives_sensible_scores():
    client = TestClient(main.app)
    keen = client.post("/predict", json=VISIT).json()
    left_at_once = client.post("/predict", json=VISIT | {
        "pageviews": 1, "seconds_on_site": 0, "product_views": 0, "add_to_carts": 0,
        "channel": "Social", "country": "never seen before", "operating_system": "never seen before",
    }).json()
    assert keen["top_5_percent"] and not left_at_once["top_5_percent"]
    assert left_at_once["probability"] < 0.005 < keen["probability"] < 0.5


@pytest.mark.parametrize("bad", [{"pageviews": -1}, {"device": "fridge"}, {"country": None}])
def test_bad_input_is_refused(client, bad):
    assert client.post("/predict", json=VISIT | bad).status_code == 422


def test_without_a_model_the_api_says_so(monkeypatch):
    monkeypatch.setattr(main, "model", None)
    client = TestClient(main.app)
    assert client.get("/health").json() == {"status": "ok", "model_loaded": False}
    assert client.post("/predict", json=VISIT).status_code == 503


def test_export_refuses_a_model_with_other_inputs():
    with pytest.raises(SystemExit):
        build_model(WEIGHT_ROWS[:-1], threshold=0.2)


def test_export_notices_when_scores_differ():
    model = build_model(WEIGHT_ROWS, threshold=0.2)
    row = {n: 1.0 for n in NUMBERS} | {c: "Other" for c in CATEGORIES}
    right = probability(model, row)
    assert biggest_difference(model, [row | {"probability": right}]) == 0
    assert biggest_difference(model, [row | {"probability": right + 0.01}]) == pytest.approx(0.01)


def test_saving_percent():
    assert saving_percent(1000, 20) == 98.0


def test_every_day_has_a_partition():
    sql = CREATE_TABLE + Path("sql/01_facts_and_dimensions.sql").read_text()
    ranges = re.findall(r"GENERATE_ARRAY\((\d+), (\d+), 1\)", sql)
    assert len(ranges) == 3
    for start, end in ranges:  # the end is not included
        assert int(start) == day_number(FIRST_DAY) and int(end) == day_number(LAST_DAY) + 1
        assert int(end) - int(start) == 366 <= 10_000


def test_scan_test_covers_the_week_it_names():
    sql = Path("sql/05_scan_test.sql").read_text()
    week = f"BETWEEN {day_number(date(2017, 7, 24))} AND {day_number(date(2017, 7, 30))}"
    assert sql.count(week) == 2
