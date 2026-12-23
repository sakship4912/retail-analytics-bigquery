"""Run sql/05_scan_test.sql and compare the data scanned by its two queries.

    python scan_test.py --project MY_PROJECT
"""

import argparse
import json
from pathlib import Path

from google.cloud import bigquery

ROOT = Path(__file__).parent


def saving_percent(plain, partitioned):
    return round((plain - partitioned) / plain * 100, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    args = parser.parse_args()
    client = bigquery.Client(project=args.project, location="US")

    sql = (ROOT / "sql/05_scan_test.sql").read_text()
    copy, plain, partitioned = [part for part in sql.split(";") if part.strip()]
    client.query(copy).result()

    # Cached answers scan nothing, so the cache must be off for a fair test.
    config = bigquery.QueryJobConfig(use_query_cache=False)
    scanned = {}
    for name, query in (("plain", plain), ("partitioned", partitioned)):
        job = client.query(query, job_config=config)
        job.result()
        # Bytes processed, not billed: small queries are billed at a 10 MB minimum.
        scanned[f"{name}_bytes"] = job.total_bytes_processed
    scanned["saving_percent"] = saving_percent(scanned["plain_bytes"], scanned["partitioned_bytes"])

    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results/scan_test.json").write_text(json.dumps(scanned, indent=2) + "\n")
    print(json.dumps(scanned, indent=2))


if __name__ == "__main__":
    main()
