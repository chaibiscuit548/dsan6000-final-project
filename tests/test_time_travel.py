import pandas as pd

from time_travel import diff_snapshots


def frame(totals: dict[str, int]) -> pd.DataFrame:
    return pd.DataFrame(
        {"date_of_census": pd.to_datetime(list(totals)).date, "total_individuals_in_shelter": list(totals.values())}
    )


def test_added_days():
    old = frame({"2024-01-01": 10, "2024-01-02": 11, "2024-01-03": 12})
    new = frame({"2024-01-01": 10, "2024-01-02": 11, "2024-01-03": 12, "2024-01-04": 13, "2024-01-05": 14})
    d = diff_snapshots(old, new)
    assert d["added_days"] == 2
    assert d["first_added"] == "2024-01-04"
    assert d["last_added"] == "2024-01-05"
    assert d["removed_days"] == 0
    assert d["revised"] == []


def test_revised_day():
    old = frame({"2024-01-01": 10, "2024-01-02": 100, "2024-01-03": 12})
    new = frame({"2024-01-01": 10, "2024-01-02": 105, "2024-01-03": 12})
    d = diff_snapshots(old, new)
    assert d["revised"] == [{"date": "2024-01-02", "old": 100, "new": 105}]
    assert d["added_days"] == 0


def test_no_change():
    old = frame({"2024-01-01": 10, "2024-01-02": 11})
    d = diff_snapshots(old, old.copy())
    assert d == {"added_days": 0, "first_added": None, "last_added": None, "removed_days": 0, "revised": []}
