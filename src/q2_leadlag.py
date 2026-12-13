"""Question 2: do evictions and homelessness 311 requests in a district lead its shelter count?

For each driver, a distributed-lag panel regression with district and month fixed effects:
    change in people in shelter (i, t) = sum_{k=1..6} b_k * driver(i, t-k) + district_i + month_t + e
Standard errors are clustered by district. The pre-set test is the joint test that all six b_k = 0.
Reverse check: add same-month and 1-3 months of FUTURE driver values; future values should not matter.

Run: uv run python src/q2_leadlag.py   (writes data/processed/q2_panel.parquet, q2_results.json)
Then: uv run python src/q2_figure.py
"""

import json
import pathlib

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = sorted((ROOT / "data" / "raw").iterdir())[-1]
PROC = ROOT / "data" / "processed"

LAGS, LEADS = range(1, 7), range(1, 4)
BORO = {"MANHATTAN": 1, "NEW YORK": 1, "BRONX": 2, "BROOKLYN": 3, "KINGS": 3,
        "QUEENS": 4, "STATEN ISLAND": 5, "RICHMOND": 5}  # some evictions use county names
N_CD = {1: 12, 2: 12, 3: 18, 4: 14, 5: 3}
DISTRICTS = [b * 100 + d for b, n in N_CD.items() for d in range(1, n + 1)]
FAMILY = ["family_cluster", "family_with_children_comm", "family_with_chidren_shelter"]
SHELTER = FAMILY + ["adult_family_shelter", "adult_shelter", "adult_shelter_comm_hotel", "adult_family_comm_hotel"]
UNIT = {"evictions": 10, "homeless_311": 100}  # effects are per +10 evictions, per +100 requests
TS = pd.Timestamp


def cd(borough: pd.Series, district: pd.Series) -> pd.Series:
    b = borough.str.upper().str.strip().map(BORO)
    d = pd.to_numeric(district, errors="coerce")
    return (b * 100 + d).where(d.between(1, b.map(N_CD)))


def build() -> pd.DataFrame:
    c = pd.read_json(RAW / "census_by_district.json", dtype=False)
    c["month"] = pd.to_datetime(c.report_date).dt.to_period("M").dt.to_timestamp()
    c["boro_cd"] = cd(c.borough, c.community_districts)  # drops 25 Westchester rows
    c[SHELTER] = c[SHELTER].apply(pd.to_numeric).fillna(0)
    c["shelter"], c["family"] = c[SHELTER].sum(axis=1), c[FAMILY].sum(axis=1)
    reported = c.month.unique()
    c = c.dropna(subset=["boro_cd"]).set_index(["boro_cd", "month"])[["shelter", "family"]]

    e = pd.read_json(RAW / "evictions.json", dtype=False)
    e = e[e.residential_commercial_ind.isin(["Residential", "R"])]
    e = e.drop_duplicates(["court_index_number", "docket_number", "eviction_apt_num", "executed_date"])
    e["month"] = pd.to_datetime(e.executed_date).dt.to_period("M").dt.to_timestamp()
    e["boro_cd"] = cd(e.borough, e.community_board)
    ev = e.groupby(["boro_cd", "month"]).size().rename("evictions")

    g = pd.read_parquet(PROC / "gold_export")  # 311 counts come from the Spark gold table
    g["month"] = pd.to_datetime(g.month)
    g = g.set_index(["boro_cd", "month"])

    idx = pd.MultiIndex.from_product([DISTRICTS, pd.date_range("2017-01-01", "2026-10-01", freq="MS")],
                                     names=["boro_cd", "month"])
    p = pd.DataFrame(index=idx).join(c).join(ev).join(g.n_311_homeless.rename("homeless_311"))
    p["evictions"] = p.evictions.fillna(0)
    # A district left out of a published month has no shelter residents (totals still match the
    # citywide daily report); a month not published at all (2019-02, -03, -07) stays missing.
    pub = p.index.get_level_values("month").isin(reported)
    p.loc[pub, ["shelter", "family"]] = p.loc[pub, ["shelter", "family"]].fillna(0)
    p.loc[(slice(None), TS("2026-02-01")), "homeless_311"] = np.nan  # 311 outage

    by = p.groupby(level="boro_cd")
    for y in ("shelter", "family"):
        p[f"d_{y}"] = by[y].diff()
        p[f"prev_{y}"] = by[y].shift()
    for x in UNIT:
        for k in LAGS:
            p[f"{x}_lag{k}"] = by[x].shift(k) / UNIT[x]
        for k in (0, *LEADS):
            p[f"{x}_lead{k}"] = by[x].shift(-k) / UNIT[x]
    p["has_shelter"] = by.shelter.transform("max") > 0  # 3 districts never host a shelter
    return p.reset_index()


def fit(df: pd.DataFrame, xs: list[str], y: str, leads: bool = False) -> dict:
    cols = [f"{x}_lag{k}" for x in xs for k in LAGS]
    if leads:
        cols += [f"{x}_lead{k}" for x in xs for k in (0, *LEADS)]
    d = df.dropna(subset=[y, *cols]).copy()
    r = smf.ols(f"{y} ~ {' + '.join(cols)} + C(boro_cd) + C(month)", d).fit(
        cov_type="cluster", cov_kwds={"groups": d.boro_cd.astype(int)}, use_t=True)
    out = {"n": len(d), "districts": d.boro_cd.nunique(), "months": d.month.nunique(),
           "from": f"{d.month.min():%Y-%m}", "to": f"{d.month.max():%Y-%m}", "drivers": {}}
    base = smf.ols(f"{y} ~ C(boro_cd) + C(month)", d).fit()
    out["partial_r2"] = round(1 - r.ssr / base.ssr, 4)
    t = stats.t.ppf(0.975, d.boro_cd.nunique() - 1)
    for x in xs:
        lag = [f"{x}_lag{k}" for k in LAGS]
        row = lambda c: {"b": r.params[c], "lo": r.params[c] - t * r.bse[c], "hi": r.params[c] + t * r.bse[c], "p": r.pvalues[c]}
        s = r.t_test(" + ".join(lag) + " = 0")
        b, se = float(np.squeeze(s.effect)), float(np.squeeze(s.sd))
        o = {"lags": {k: row(f"{x}_lag{k}") for k in LAGS},
             "joint_p": float(r.f_test(", ".join(f"{c} = 0" for c in lag)).pvalue),
             "sum": {"b": b, "lo": b - t * se, "hi": b + t * se, "p": float(np.squeeze(s.pvalue))}}
        if leads:
            ld = [f"{x}_lead{k}" for k in LEADS]
            o["leads"] = {k: row(f"{x}_lead{k}") for k in (0, *LEADS)}
            o["leads_joint_p"] = float(r.f_test(", ".join(f"{c} = 0" for c in ld)).pvalue)
        # "within" SD: how much the driver moves once district and month averages are removed
        o["within_sd"] = float(smf.ols(f"{lag[0]} ~ C(boro_cd) + C(month)", d).fit().resid.std())
        out["drivers"][x] = o
    return out


def main() -> None:
    p = build()
    p.to_parquet(PROC / "q2_panel.parquet")
    m = p[p.has_shelter]
    w = lambda d, c: d.assign(**{c: d[c].clip(*d[c].quantile([0.01, 0.99]))})
    # a lag falls in the moratorium (2020-03..2022-01) for outcome months 2020-04..2022-07
    no_mor = m[~m.month.between("2020-03-01", "2022-07-01")]
    post = m[m.month >= "2022-08-01"]
    logd = m[(m.shelter >= 100) & (m.prev_shelter >= 100)].copy()
    logd["dlog"] = 100 * np.log(logd.shelter / logd.prev_shelter)
    ev, sr = ["evictions"], ["homeless_311"]
    # June-July 2021: Midtown Manhattan (104, 105) lost ~3,000 shelter residents. Added after the
    # first run, to find out why the 311 result disappears in later data.
    hotel = m.month.isin([TS("2021-06-01"), TS("2021-07-01")])
    res = {
        "main_evictions": fit(m, ev, "d_shelter"),
        "main_311": fit(m, sr, "d_shelter"),
        "reverse_evictions": fit(m, ev, "d_shelter", leads=True),
        "reverse_311": fit(m, sr, "d_shelter", leads=True),
        "ev_no_moratorium": fit(no_mor, ev, "d_shelter"),
        "ev_post_2022_08": fit(post, ev, "d_shelter"),
        "ev_pre_2020_03": fit(m[m.month < "2020-03-01"], ev, "d_shelter"),
        "ev_jumps_capped": fit(w(m, "d_shelter"), ev, "d_shelter"),
        "ev_families_only": fit(m, ev, "d_family"),
        "ev_families_post": fit(post, ev, "d_family"),
        "ev_all_59": fit(p, ev, "d_shelter"),
        "ev_pct_change": fit(logd, ev, "dlog"),
        "311_from_2021_09": fit(m[m.month >= "2021-09-01"], sr, "d_shelter"),
        "311_post_2022_08": fit(post, sr, "d_shelter"),
        "311_before_outage": fit(m[m.month < "2026-02-01"], sr, "d_shelter"),
        "311_jumps_capped": fit(w(m, "d_shelter"), sr, "d_shelter"),
        "311_all_59": fit(p, sr, "d_shelter"),
        "311_pct_change": fit(logd, sr, "dlog"),
        "311_no_jun_jul_2021": fit(m[~hotel], sr, "d_shelter"),
        "311_no_midtown": fit(m[~m.boro_cd.isin([104, 105])], sr, "d_shelter"),
        "311_no_manhattan": fit(m[m.boro_cd >= 200], sr, "d_shelter"),
        "311_no_manhattan_no_jj": fit(m[(m.boro_cd >= 200) & ~hotel], sr, "d_shelter"),
        "311_no_manhattan_no_bk1": fit(m[(m.boro_cd >= 200) & (m.boro_cd != 301)], sr, "d_shelter"),
        "311_no_3_districts": fit(m[~m.boro_cd.isin([104, 105, 301])], sr, "d_shelter"),
        "ev_pre_families": fit(m[m.month < "2020-03-01"], ev, "d_family"),
        "both_together": fit(m, ev + sr, "d_shelter"),
        "both_post_2022_08": fit(post, ev + sr, "d_shelter"),
    }
    (PROC / "q2_results.json").write_text(json.dumps(res, indent=1))
    for name, r in res.items():
        for x, o in r["drivers"].items():
            s = o["sum"]
            extra = f"  FUTURE joint p={o['leads_joint_p']:.3f}" if "leads" in o else ""
            print(f"{name:20s} {x:12s} n={r['n']:5d} {r['from']}..{r['to']}  joint p={o['joint_p']:.3f}  "
                  f"sum={s['b']:+.1f} [{s['lo']:+.1f},{s['hi']:+.1f}] p={s['p']:.3f}  R2+={r['partial_r2']:.4f} wsd={o['within_sd']:.2f}{extra}")
    for k in ("main_evictions", "main_311", "reverse_evictions", "reverse_311"):
        for x, o in res[k]["drivers"].items():
            for part in ("leads", "lags"):
                for j, v in o.get(part, {}).items():
                    print(f"{k} {part}{j}: {v['b']:+.2f} [{v['lo']:+.2f},{v['hi']:+.2f}] p={v['p']:.3f}")


if __name__ == "__main__":
    main()
