"""Download raw data for the EDA. Saves API responses unchanged under data/raw/<ingest_date>/.

Run: uv run python src/download.py
"""

import datetime as dt
import json
import pathlib

import requests

BASE = "https://data.cityofnewyork.us/resource"
OUT = pathlib.Path(__file__).resolve().parents[1] / "data" / "raw" / dt.date.today().isoformat()
PAGE = 50_000

DATASETS = {
    # name: (dataset id, extra SoQL params)
    "dhs_daily": ("k46n-sa2m", {"$order": "date_of_census"}),
    "dhs_daily_hist": ("dwrg-kzni", {"$order": "date_of_census"}),
    "census_by_district": ("veav-vj3r", {"$order": "report_date"}),
    "evictions": ("6z8x-wfk4", {"$order": "executed_date"}),
    # Local Law 79 multi-agency census: shows the asylum-seeker emergency centers (HERRCs)
    # that the DHS Daily Report leaves out. Monthly, from 2023-05.
    "ll79_temp_housing": (
        "jiwc-ncpi",
        {"$where": "category='Average daily overnight census'", "$order": "data_period"},
    ),
    # 311 is 23M+ rows; for EDA pull only 3 columns of the homelessness complaints (~500K rows).
    # Exact types: a LIKE scan or a server-side GROUP BY times out.
    # "Homeless Encampment" became "Encampment" in 2020.
    "sr311_homeless": (
        "erm2-nwe9",
        {
            "$select": "unique_key, created_date, complaint_type, community_board",
            "$where": "complaint_type in ('Homeless Person Assistance', 'Homeless Encampment', "
            "'Encampment', 'Homeless Street Condition')",
            "$order": "unique_key",
        },
    ),
}
NOAA_URL = "https://noaa-ghcn-pds.s3.amazonaws.com/csv/by_station/USW00094728.csv"  # Central Park


def fetch_all(dataset_id: str, params: dict) -> list[dict]:
    rows, offset = [], 0
    while True:
        r = requests.get(
            f"{BASE}/{dataset_id}.json",
            params={**params, "$limit": PAGE, "$offset": offset},
            timeout=300,
        )
        r.raise_for_status()
        batch = r.json()
        rows.extend(batch)
        if len(batch) < PAGE:
            return rows
        offset += PAGE


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (dataset_id, params) in DATASETS.items():
        if (OUT / f"{name}.json").exists():
            continue
        rows = fetch_all(dataset_id, params)
        (OUT / f"{name}.json").write_text(json.dumps(rows))
        print(f"{name}: {len(rows):,} rows")
    r = requests.get(NOAA_URL, timeout=300)
    r.raise_for_status()
    (OUT / "noaa_central_park.csv").write_bytes(r.content)
    print(f"noaa_central_park: {r.content.count(b'\n'):,} lines")


if __name__ == "__main__":
    main()
