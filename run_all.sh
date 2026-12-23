#!/usr/bin/env bash
# Run steps 1 to 4 in Cloud Shell and export the model for the API.
#   bash run_all.sh MY_PROJECT
set -euo pipefail
PROJECT=${1:?Usage: bash run_all.sh YOUR_PROJECT_ID}
cd "$(dirname "$0")"

run_sql() {
  echo "== $1"
  bq --project_id="$PROJECT" --location=US query --use_legacy_sql=false --max_rows=50 < "sql/$1"
}

gcloud services enable bigquery.googleapis.com --project "$PROJECT"
python3 -m venv .venv
.venv/bin/pip install --quiet -r requirements.txt
mkdir -p results

echo "== Loading one week twice: the visit count must not change"
WEEK=(--start 2017-07-26 --end 2017-08-01)
.venv/bin/python load_raw.py --project "$PROJECT" "${WEEK[@]}" | tee results/load_week_first.txt
.venv/bin/python load_raw.py --project "$PROJECT" "${WEEK[@]}" | tee results/load_week_second.txt
if [ "$(tail -1 results/load_week_first.txt)" != "$(tail -1 results/load_week_second.txt)" ]; then
  echo "Loading the same week twice changed the visit count." >&2
  exit 1
fi

echo "== Loading the full year (366 days)"
.venv/bin/python load_raw.py --project "$PROJECT" | tee results/load_year.txt

run_sql 01_facts_and_dimensions.sql
run_sql 02_daily_channel.sql
.venv/bin/python scan_test.py --project "$PROJECT"
run_sql 03_features.sql
run_sql 04_model.sql
.venv/bin/python export_model.py --project "$PROJECT"

if ! run_sql 06_boosted_tree.sql; then
  echo "The boosted tree did not train. The rest of the results are still good."
fi

run_sql 07_analysis.sql | tee results/analysis.txt
bq --project_id="$PROJECT" --location=US query --use_legacy_sql=false --format=prettyjson \
  'SELECT * FROM shop.model_scores ORDER BY model' | tee results/model_scores.json

echo "Done. Your numbers are in results/ and the API model is api/model.json."
