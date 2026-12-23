"""Save the logistic regression to api/model.json so the API can run without BigQuery.

A logistic regression is only a list of weights, so the API can do the sum
itself. This script checks that its answers match BigQuery's before saving.

    python export_model.py --project MY_PROJECT
"""

import argparse
import json
from pathlib import Path

from google.cloud import bigquery

from api.scoring import CATEGORIES, NUMBERS, probability

ROOT = Path(__file__).parent

WEIGHTS = "SELECT * FROM ML.WEIGHTS(MODEL shop.return_buyer_logreg)"
SCORES = "SELECT * FROM shop.model_scores WHERE model = 'logistic regression'"
# FARM_FINGERPRINT gives a random-looking but repeatable sample.
SAMPLE = """
SELECT f.*, s.probability
FROM shop.visitor_features AS f
JOIN shop.scored_logreg AS s ON s.visitor_id = f.visitor_id
ORDER BY FARM_FINGERPRINT(f.visitor_id)
LIMIT 2000
"""


def build_model(weight_rows, threshold):
    """Turn the rows of ML.WEIGHTS into the dictionary that the API loads."""
    model = {"intercept": 0.0, "numbers": {}, "categories": {}, "threshold": threshold}
    for row in weight_rows:
        name = row["processed_input"]
        if name == "__INTERCEPT__":
            model["intercept"] = row["weight"]
        elif row["category_weights"]:
            model["categories"][name] = {c["category"]: c["weight"] for c in row["category_weights"]}
        else:
            model["numbers"][name] = row["weight"]
    if set(model["numbers"]) != set(NUMBERS) or set(model["categories"]) != set(CATEGORIES):
        raise SystemExit("The model's inputs do not match the ones in api/scoring.py")
    return model


def biggest_difference(model, rows):
    return max(abs(probability(model, row) - row["probability"]) for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    args = parser.parse_args()
    client = bigquery.Client(project=args.project, location="US")

    scores = dict(next(iter(client.query(SCORES).result())))
    model = build_model(client.query(WEIGHTS).result(), scores["threshold"])
    gap = biggest_difference(model, client.query(SAMPLE).result())
    if gap > 0.0001:
        raise SystemExit(f"Not saved: scores differ from BigQuery's by up to {gap:.6f}")

    (ROOT / "api/model.json").write_text(json.dumps(model, indent=2) + "\n")
    print(f"Saved api/model.json. Biggest difference from BigQuery: {gap:.8f}")


if __name__ == "__main__":
    main()
