"""Collect the chart data for the slides into presentation/slide_data.json.

Run: uv run python src/slide_data.py
"""

import json
import pathlib

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"

m = pd.read_parquet(PROC / "monthly_panel.parquet").loc["2021":"2026-10"]
full = pd.read_parquet(PROC / "dhs_daily_unified.parquet").total.resample("MS").mean().loc[:"2026-10"].interpolate()
y = m.groupby(m.index.year)[["fwc", "homeless_311"]].mean()
q2 = json.loads((PROC / "q2_results.json").read_text())
q3 = json.loads((PROC / "q3_results.json").read_text())["main"]["models"]
out = {
    "months": [f"{t:%Y}" for t in m.index],
    "total": m.total.round().astype(int).tolist(),
    "fwc": m.fwc.round().astype(int).tolist(),
    "sr311": [None if pd.isna(v) else int(v) for v in m.homeless_311],
    "total_since_2013": full.round().astype(int).tolist(),
    "pct_2022_2023": {c: round((y.loc[2023, c] / y.loc[2022, c] - 1) * 100) for c in y},
    "q2": {x: q2[k]["drivers"][x]["lags"] for k, x in [("main_evictions", "evictions"), ("main_311", "homeless_311")]},
    "q3": {k: v["mae"] for k, v in q3.items()},
}
(ROOT / "presentation" / "slide_data.json").write_text(json.dumps(out))
print(out["pct_2022_2023"], len(out["months"]), out["q3"], max(out["total"]))
