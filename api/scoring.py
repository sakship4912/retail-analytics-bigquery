"""The logistic regression's sum: weights times inputs, squeezed to 0..1."""

import math

NUMBERS = [
    "log_pageviews",
    "log_seconds_on_site",
    "log_product_views",
    "log_add_to_carts",
    "reached_checkout",
    "bought_first_visit",
]
CATEGORIES = ["channel", "device", "operating_system", "country"]


def features_from_visit(visit, model):
    """Prepare one visit exactly as sql/03_features.sql does."""
    known_countries = model["categories"]["country"]
    return {
        "log_pageviews": math.log1p(visit["pageviews"]),
        "log_seconds_on_site": math.log1p(visit["seconds_on_site"]),
        "log_product_views": math.log1p(visit["product_views"]),
        "log_add_to_carts": math.log1p(visit["add_to_carts"]),
        "reached_checkout": int(visit["reached_checkout"]),
        "bought_first_visit": int(visit["bought"]),
        "channel": visit["channel"],
        "device": visit["device"],
        "operating_system": visit["operating_system"],
        "country": visit["country"] if visit["country"] in known_countries else "Other",
    }


def probability(model, features):
    total = model["intercept"]
    for name, weight in model["numbers"].items():
        total += weight * features[name]
    for name, weights in model["categories"].items():
        # A value never seen in training adds nothing, as in BigQuery.
        total += weights.get(features[name], 0.0)
    return 1 / (1 + math.exp(-total))
