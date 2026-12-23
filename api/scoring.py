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

# What the training data calls a value it can't place. Sending an unfamiliar value
# straight to the model would add nothing to the sum, while every known value takes
# something away, so the score would come out far too high.
FALLBACKS = {"channel": "(Other)", "operating_system": "(not set)", "country": "Other"}


def features_from_visit(visit, model):
    """Prepare one visit as sql/03_features.sql does."""
    def known(name):
        value = visit[name]
        return value if value in model["categories"][name] else FALLBACKS[name]

    return {
        "log_pageviews": math.log1p(visit["pageviews"]),
        "log_seconds_on_site": math.log1p(visit["seconds_on_site"]),
        "log_product_views": math.log1p(visit["product_views"]),
        "log_add_to_carts": math.log1p(visit["add_to_carts"]),
        "reached_checkout": int(visit["reached_checkout"]),
        "bought_first_visit": int(visit["bought"]),
        "channel": known("channel"),
        "device": visit["device"],
        "operating_system": known("operating_system"),
        "country": known("country"),
    }


def probability(model, features):
    total = model["intercept"]
    for name, weight in model["numbers"].items():
        total += weight * features[name]
    for name, weights in model["categories"].items():
        # A value never seen in training adds nothing, as in BigQuery.
        total += weights.get(features[name], 0.0)
    return 1 / (1 + math.exp(-total))
