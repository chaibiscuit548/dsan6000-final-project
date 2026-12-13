"""Question 3: do evictions, 311 requests and weather improve a forecast of next month's family count?

Target: monthly average of people in families with children in DHS shelters, citywide. Every model
forecasts next month's CHANGE, which is added to this month's count.
Backtest: for each month from 2023-01 to 2026-10, fit on earlier months only (from 2020-01) and
forecast one month ahead. Ridge strength is also chosen using earlier months only.

Weather: data/weather/ncei_USW00094728.csv (the noaa-ghcn-pds copy stops on 2025-02-05), from
https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/USW00094728.csv

Run: uv run python src/q3_forecast.py   (writes data/processed/q3_results.json, q3_forecasts.parquet)
Then: uv run python src/q3_figure.py
"""

import json
import pathlib

import numpy as np
import pandas as pd
from scipy import stats

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
TRAIN_FROM, TEST_FROM, TEST_TO = "2020-01-01", "2023-01-01", "2026-10-01"
ALPHAS = [0.1, 1, 3, 10, 30, 100, 300, 1000]
INNER = 12  # months held out, one at a time, to choose the ridge strength

SETS = {  # feature groups: r = recent changes, s = season, e = evictions, c = 311 calls, w = weather
    "Recent trend + season": "rs",
    "+ evictions": "rse",
    "+ 311 requests": "rsc",
    "+ weather": "rsw",
    "+ all three": "rsecw",
}


def features(target: str = "fwc") -> pd.DataFrame:
    """One row per TARGET month; every feature is known by the end of the month before."""
    m = pd.read_parquet(PROC / "monthly_panel.parquet").asfreq("MS")
    w = pd.read_csv(ROOT / "data/weather/ncei_USW00094728.csv", usecols=["DATE", "TMIN"], parse_dates=["DATE"])
    tmin = w.set_index("DATE").TMIN.div(10).loc["2016":]  # degrees C
    m["tmin"] = tmin.resample("MS").mean()
    m["freeze"] = (tmin <= 0).resample("MS").sum()
    # Feb 2026 311 outage: use the same month a year earlier
    m["homeless_311"] = m.homeless_311.fillna(m.homeless_311.shift(12))
    y, d = m[target], m[target].diff()
    f = pd.DataFrame({"y": y, "prev": y.shift(1), "dy": d})
    for k in (1, 2, 3):
        f[f"r_d{k}"] = d.shift(k)
        f[f"e_{k}"] = m.residential_evictions.shift(k)
        f[f"c_{k}"] = m.homeless_311.shift(k)
    f["w_tmin"], f["w_freeze"] = m.tmin.shift(1), m.freeze.shift(1)
    a = 2 * np.pi * f.index.month / 12
    f["s_sin"], f["s_cos"] = np.sin(a), np.cos(a)
    return f


def ridge(X, y, x0, alpha):
    mu, sd = X.mean(0), X.std(0)
    sd = np.where(sd > 0, sd, 1)
    Z, yb = (X - mu) / sd, y.mean()
    b = np.linalg.solve(Z.T @ Z + alpha * np.eye(Z.shape[1]), Z.T @ (y - yb))
    return yb + ((x0 - mu) / sd) @ b


def backtest(f: pd.DataFrame, groups: str, start: str = TRAIN_FROM, alpha: float | None = None) -> pd.Series:
    cols = [c for c in f if c[0] in groups and c[1] == "_"]
    d = f.loc[start:].dropna(subset=["dy", *cols])
    X, y = d[cols].to_numpy(float), d.dy.to_numpy()
    out = {}
    for t in pd.date_range(TEST_FROM, TEST_TO, freq="MS"):
        i = d.index.get_loc(t)
        a = alpha
        if a is None:
            err = [sum(abs(ridge(X[:j], y[:j], X[j], a_) - y[j]) for j in range(i - INNER, i)) for a_ in ALPHAS]
            a = ALPHAS[int(np.argmin(err))]
        out[t] = d.prev.iloc[i] + ridge(X[:i], y[:i], X[i], a)
    return pd.Series(out)


def compare(e: pd.Series, base: pd.Series, rng) -> dict:
    """Gain in mean absolute error over a baseline (positive = better). Block bootstrap CI and a
    Diebold-Mariano test with the Harvey-Leybourne-Newbold small-sample correction (h = 1)."""
    g = (base.abs() - e.abs()).to_numpy()
    n, L = len(g), 4
    s = rng.integers(0, n, (10_000, int(np.ceil(n / L))))
    boot = g[((s[..., None] + np.arange(L)) % n).reshape(10_000, -1)[:, :n]].mean(1)
    dm = g.mean() / (g.std(ddof=1) / np.sqrt(n)) if g.std() else 0.0  # HLN factor at h=1 gives ddof=1
    return {"gain": g.mean(), "lo": np.quantile(boot, 0.025), "hi": np.quantile(boot, 0.975),
            "p": float(2 * stats.t.sf(abs(dm), n - 1))}


def evaluate(f: pd.DataFrame, sets: dict = SETS, **kw) -> tuple[pd.DataFrame, dict]:
    test = f.loc[TEST_FROM:TEST_TO]
    P = pd.DataFrame({"Same as this month": test.prev, "Same change as last month": test.prev + test.r_d1,
                      **{n: backtest(f, g, **kw) for n, g in sets.items()}})
    P.insert(0, "actual", test.y)
    return P, score(P)


def score(P: pd.DataFrame) -> dict:
    rng = np.random.default_rng(6000)
    E = P.drop(columns="actual").sub(P.actual, axis=0)
    best = E[["Same as this month", "Recent trend + season"]].abs().mean().idxmin()  # planned baselines
    return {"n": len(E), "baseline": best, "models": {
        c: {"mae": E[c].abs().mean(), "mape": (E[c].abs() / P.actual).mean() * 100, "rmse": (E[c] ** 2).mean() ** 0.5,
            "vs_best": compare(E[c], E[best], rng), "vs_trend": compare(E[c], E["Recent trend + season"], rng)} for c in E}}


def main() -> None:
    f = features()
    P, main_res = evaluate(f)
    P.to_parquet(PROC / "q3_forecasts.parquet")
    jump = P.index.isin(pd.to_datetime(["2024-04-01", "2024-05-01"]))  # jump on Apr 16 hits both averages
    res = {"main": main_res, "no_apr_may_2024": score(P[~jump]),
           "2023-01..2024-06": score(P.loc[:"2024-06"]), "2024-07..2026-10": score(P.loc["2024-07":]),
           "train_from_2021_03": evaluate(f, start="2021-03-01")[1],
           "fixed_alpha_10": evaluate(f, alpha=10)[1],
           "households": evaluate(features("fwc_households"))[1],
           "train_2017_no_311": evaluate(f, {k: v for k, v in SETS.items() if "c" not in v}, start="2017-01-01")[1]}
    (PROC / "q3_results.json").write_text(json.dumps(res, indent=1, default=float))
    for k, r in res.items():
        print(f"\n{k}: n={r['n']}  best planned baseline = {r['baseline']}")
        for c, v in r["models"].items():
            g, h = v["vs_best"], v["vs_trend"]
            print(f"  {c:26s} MAE {v['mae']:7.1f} ({v['mape']:.2f}%) RMSE {v['rmse']:7.1f} | vs best {g['gain']:+6.1f} [{g['lo']:+.0f},{g['hi']:+.0f}] p={g['p']:.3f} | vs trend {h['gain']:+6.1f} [{h['lo']:+.0f},{h['hi']:+.0f}] p={h['p']:.3f}")


if __name__ == "__main__":
    main()
