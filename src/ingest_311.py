"""Bronze ingest: land the full 311 Service Requests table (2020-present, ~23M rows) in S3.

Each calendar month is pulled from the NYC Open Data API and written unchanged, one JSON
record per line, gzipped, to:

    s3://<bucket>/shelter-lakehouse/bronze/sr311/ingest_date=<today>/created_month=YYYY-MM/part-0000.json.gz

One file per month gives Spark ~80 input files to read in parallel. Months already in S3 for
this ingest_date are skipped, so the script can be re-run after a failure.

Run:  uv run python src/ingest_311.py [--months 2024-01 2024-02] [--workers 4]
"""

import argparse
import datetime as dt
import gzip
import json
import pathlib
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import boto3
import requests

BUCKET = "dsan6000-bm1262"
PREFIX = "shelter-lakehouse/bronze/sr311"
URL = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
PAGE = 50_000
FIRST_MONTH = dt.date(2020, 1, 1)  # the dataset starts on 2020-01-01

s3 = boto3.client("s3")


def months(start: dt.date, end: dt.date) -> list[dt.date]:
    out, m = [], start.replace(day=1)
    while m <= end:
        out.append(m)
        m = (m + dt.timedelta(days=32)).replace(day=1)
    return out


def get(params: dict) -> list[dict]:
    for attempt in range(6):
        try:
            r = requests.get(URL, params=params, timeout=600)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError):
            if attempt == 5:
                raise
            time.sleep(10 * 2**attempt)
    raise AssertionError


def ingest_month(month: dt.date, ingest_date: str) -> tuple[str, int, int]:
    """Pull one month of 311 rows into a gzipped JSON-lines file and upload it."""
    nxt = (month + dt.timedelta(days=32)).replace(day=1)
    key = f"{PREFIX}/ingest_date={ingest_date}/created_month={month:%Y-%m}/part-0000.json.gz"
    where = f"created_date >= '{month:%Y-%m-%d}T00:00:00' AND created_date < '{nxt:%Y-%m-%d}T00:00:00'"
    n, offset = 0, 0
    with tempfile.NamedTemporaryFile(suffix=".json.gz") as tmp:
        with gzip.open(tmp.name, "wt", encoding="utf-8") as f:
            while True:
                batch = get({"$where": where, "$order": "unique_key", "$limit": PAGE, "$offset": offset})
                for row in batch:
                    f.write(json.dumps(row, separators=(",", ":")) + "\n")
                n += len(batch)
                if len(batch) < PAGE:
                    break
                offset += PAGE
        size = pathlib.Path(tmp.name).stat().st_size
        s3.upload_file(tmp.name, BUCKET, key)
    return f"{month:%Y-%m}", n, size


def done_months(ingest_date: str) -> set[str]:
    paginator = s3.get_paginator("list_objects_v2")
    out = set()
    for page in paginator.paginate(Bucket=BUCKET, Prefix=f"{PREFIX}/ingest_date={ingest_date}/"):
        for obj in page.get("Contents", []):
            out.add(obj["Key"].split("created_month=")[1][:7])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", nargs="*", help="YYYY-MM months to pull (default: all)")
    ap.add_argument("--ingest-date", default=dt.date.today().isoformat())
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()

    todo = (
        [dt.date.fromisoformat(m + "-01") for m in a.months]
        if a.months
        else months(FIRST_MONTH, dt.date.today())
    )
    skip = done_months(a.ingest_date)
    todo = [m for m in todo if f"{m:%Y-%m}" not in skip]
    print(f"{len(todo)} months to pull, {len(skip)} already in S3", flush=True)

    t0, total_rows, total_bytes = time.time(), 0, 0
    with ThreadPoolExecutor(a.workers) as pool:
        futures = [pool.submit(ingest_month, m, a.ingest_date) for m in todo]
        for fut in as_completed(futures):
            m, n, size = fut.result()
            total_rows += n
            total_bytes += size
            print(f"{m}: {n:,} rows, {size / 1e6:,.1f} MB gz  [{time.time() - t0:,.0f}s]", flush=True)
    print(f"done: {total_rows:,} rows, {total_bytes / 1e9:,.2f} GB gz in {time.time() - t0:,.0f}s")


if __name__ == "__main__":
    main()
