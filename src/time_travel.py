"""Time travel over silver.dhs_daily: the census as the lakehouse held it at each load.

Every Iceberg commit makes a new metadata file, and every commit that changes data makes a new
snapshot. Reading a table at an older snapshot returns the rows (and the schema) it had then.

Run: SCRIPT=src/time_travel.py scripts/run_lakehouse.sh   (local[2]; writes data/processed/time_travel.json)
Test: uv run pytest tests/test_time_travel.py
"""

import json
import pathlib

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed" / "time_travel.json"
TABLE = "lh.silver.dhs_daily"
KEY, VALUE = "date_of_census", "total_individuals_in_shelter"


def diff_snapshots(old: pd.DataFrame, new: pd.DataFrame, key: str = KEY, value: str = VALUE) -> dict:
    """Days added, removed and revised (value changed) between two versions of a daily table."""
    m = old[[key, value]].merge(new[[key, value]], on=key, how="outer", suffixes=("_old", "_new"), indicator=True)
    added = sorted(m.loc[m["_merge"] == "right_only", key])
    both = m[m["_merge"] == "both"]
    changed = both[both[f"{value}_old"] != both[f"{value}_new"]].sort_values(key)
    return {
        "added_days": len(added),
        "first_added": str(added[0]) if added else None,
        "last_added": str(added[-1]) if added else None,
        "removed_days": int((m["_merge"] == "left_only").sum()),
        "revised": [
            {"date": str(r[key]), "old": int(r[f"{value}_old"]), "new": int(r[f"{value}_new"])}
            for _, r in changed.iterrows()
        ],
    }


def main() -> None:
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.appName("shelter-time-travel").getOrCreate()
    snaps = spark.sql(
        f"SELECT snapshot_id, committed_at, operation FROM {TABLE}.snapshots ORDER BY committed_at"
    ).collect()
    log = spark.sql(
        f"SELECT timestamp, file, latest_snapshot_id FROM {TABLE}.metadata_log_entries ORDER BY timestamp"
    ).collect()

    out, frames = [], []
    for s in snaps:
        df = spark.sql(f"SELECT * FROM {TABLE} VERSION AS OF {s.snapshot_id}")
        cols = df.columns
        date_col = KEY  # same column in every schema version: only the 5 family columns were renamed
        total_col = VALUE if VALUE in cols else next(c for c in cols if c.startswith("total_individuals"))
        pdf = df.select(date_col, total_col).toPandas().rename(columns={total_col: VALUE}).sort_values(KEY)
        frames.append(pdf)
        out.append({
            "snapshot_id": s.snapshot_id,
            "committed_at": s.committed_at.isoformat(timespec="seconds"),
            "operation": s.operation,
            "rows": len(pdf),
            "first_date": str(pdf[KEY].iloc[0]),
            "last_date": str(pdf[KEY].iloc[-1]),
            "last_total": int(pdf[VALUE].iloc[-1]),
            "columns": cols,
        })

    result = {
        "table": TABLE.removeprefix("lh."),
        "snapshots": out,
        "metadata_log": [
            {"timestamp": e.timestamp.isoformat(timespec="seconds"), "file": e.file.rsplit("/", 1)[-1],
             "snapshot_id": e.latest_snapshot_id}
            for e in log
        ],
        "diff_latest": {
            "from_snapshot": out[-2]["snapshot_id"],
            "to_snapshot": out[-1]["snapshot_id"],
            **diff_snapshots(frames[-2], frames[-1]),
        },
    }
    OUT.write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))
    spark.stop()


if __name__ == "__main__":
    main()
