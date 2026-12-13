"""EDA: clean the raw pulls, write tidy monthly tables, and draw the two report figures.

Run: uv run python src/eda.py
"""

import json
import pathlib

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import MaxNLocator
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = sorted((ROOT / "data" / "raw").iterdir())[-1]  # latest ingest_date folder
PROC = ROOT / "data" / "processed"
FIG = ROOT / "figures"

# Historical DHS file truncates five column names; map them to the current names.
HIST_RENAME = {
    "families_with_children_in": "families_with_children_in_shelter",
    "adults_in_families_with": "adults_in_families_with_children_in_shelter",
    "children_in_families_with": "children_in_families_with_children_in_shelter",
    "total_individuals_in_families": "total_individuals_in_families_with_children_in_shelter_",
    "individuals_in_adult_families": "individuals_in_adult_families_in_shelter",
}
# One-day jumps of 1,000+ people that persist: likely reporting changes, not real moves.
LEVEL_SHIFTS = ["2014-04-02", "2019-04-09", "2021-07-01", "2024-04-16"]
ASYLUM = ("2022-05-01", "2024-06-30")  # main asylum-seeker arrival period
OUTAGE_311 = "2026-02-01"  # month dropped from the 311 series (see main)
MORATORIUM = ("2020-03-17", "2022-01-15")  # NY eviction moratorium

# Reference palette (dataviz skill), light mode, categorical slots 1-4 in fixed order.
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
INK, INK2, GRID, SURFACE, BAND = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff", "#efeeea"


def load_dhs() -> pd.DataFrame:
    hist = pd.read_json(RAW / "dhs_daily_hist.json").rename(columns=HIST_RENAME)
    cur = pd.read_json(RAW / "dhs_daily.json")
    d = pd.concat([hist, cur], ignore_index=True)
    d["date"] = pd.to_datetime(d.pop("date_of_census"))
    return d.set_index("date").sort_index()


def load_evictions() -> pd.Series:
    e = pd.read_json(RAW / "evictions.json")
    e["date"] = pd.to_datetime(e.executed_date)
    e = e[e.residential_commercial_ind.isin(["Residential", "R"])]  # two codings of the same flag
    e = e.drop_duplicates(["court_index_number", "docket_number", "eviction_apt_num", "date"])
    return e.set_index("date").resample("MS").size().rename("residential_evictions")


def load_311() -> pd.Series:
    s = pd.read_json(RAW / "sr311_homeless.json")
    s["date"] = pd.to_datetime(s.created_date)
    return s.set_index("date").resample("MS").size().rename("homeless_311")


def load_ll79() -> pd.DataFrame:
    """Monthly census for DHS-administered facilities and HERRCs from the Local Law 79 report."""
    d = pd.read_json(RAW / "ll79_temp_housing.json")
    d["month"] = pd.to_datetime(d.data_period.astype(str), format="%Y%m")
    num = lambda c: pd.to_numeric(d[c], errors="coerce") if c in d else pd.Series(float("nan"), index=d.index)
    parts = num("total_adults_in_families").fillna(0) + num("total_children").fillna(0) + num("total_single_adults").fillna(0)
    d["total"] = num("total").fillna(parts)  # DHS rows have no total column
    herrc = d[d.facility_or_program_type.str.contains("HERRC")].groupby("month").total.sum()
    dhs = d[d.facility_or_program_type == "DHS-administered facilities"].groupby("month").total.sum()
    return pd.DataFrame({"ll79_dhs": dhs.where(dhs > 0), "herrc": herrc})


# Match the report body font (Carlito = metric-compatible Calibri) and size.
for _f in (ROOT / "fonts").glob("Carlito-*.ttf"):
    font_manager.fontManager.addfont(str(_f))
plt.rcParams.update({"font.family": "Carlito", "font.size": 8, "axes.titlesize": 8.5})
FIG_W = 7.4  # report text width in inches, so figures print at 1:1 scale
NEUTRAL = "#3d3d3a"  # single-series lines: neutral, so blue keeps meaning "families"


def style(ax):
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=8, length=0, pad=3)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v / 1000:g}K" if v >= 1000 else f"{v:.0f}")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))


def fig_census(m: pd.DataFrame, path: pathlib.Path) -> None:
    groups = [
        ("fwc", "Families with children"),
        ("af", "Adult families"),
        ("men", "Single men"),
        ("women", "Single women"),
    ]
    fig, ax = plt.subplots(figsize=(FIG_W, 2.5), dpi=300)
    a0, a1 = pd.to_datetime(ASYLUM)
    ax.axvspan(a0, a1, color=BAND, lw=0, zorder=0)
    ax.text(a0 + (a1 - a0) / 2, 108_500, "Asylum-seeker arrivals", ha="center", va="top",
            fontsize=7.5, color=INK2)
    ax.stackplot(m.index, *[m[k] for k, _ in groups], colors=SERIES, edgecolor=SURFACE,
                 linewidth=0.8, zorder=2)

    # legend box, listed top-to-bottom in the same order as the stack
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in SERIES]
    names = [n for _, n in groups]
    ax.legend(handles[::-1], names[::-1], loc="upper left", ncol=2, fontsize=8,
              frameon=True, facecolor=SURFACE, edgecolor=GRID, framealpha=1,
              handlelength=1, handleheight=1, borderpad=0.6, columnspacing=1.4)

    style(ax)
    ax.set_ylim(0, 109_000)
    ax.set_yticks(range(0, 100_001, 20_000))
    ax.set_xlim(m.index[0], m.index[-1])
    ax.xaxis.set_major_locator(mdates.YearLocator(2))
    fig.subplots_adjust(left=0.055, right=0.99, top=0.97, bottom=0.1)
    fig.savefig(path)
    plt.close(fig)


def fig_drivers(df: pd.DataFrame, path: pathlib.Path) -> None:
    panels = [
        ("residential_evictions", "Residential evictions per month", MORATORIUM),
        ("homeless_311", "311 homelessness requests per month", None),
    ]
    x0, x1 = pd.Timestamp("2017-01-01"), df.index[-1]
    fig, axes = plt.subplots(1, 2, figsize=(FIG_W, 1.75), dpi=300)
    for ax, (col, title, band) in zip(axes, panels):
        smooth = df[col].rolling(3, min_periods=3).mean()  # NaN outage month stays a gap
        if band:
            b0, b1 = pd.to_datetime(band)
            ax.axvspan(b0, b1, color=BAND, lw=0)
            ax.text(b0 + (b1 - b0) / 2, smooth.max() * 1.02, "Moratorium",
                    ha="center", va="top", fontsize=7.5, color=INK2)
        ax.plot(smooth.index, smooth, color=NEUTRAL, lw=1.4)
        style(ax)
        ax.set_ylim(0, smooth.max() * 1.08)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5, steps=[1, 2, 5, 10]))
        start = df[col].first_valid_index()
        if start > x0 + pd.Timedelta(days=365):  # series starts late: mark where its data begins
            ax.axvline(start, color=INK2, lw=0.8, ls=(0, (3, 2)))
            ax.text(start - pd.Timedelta(days=40), smooth.max() * 1.02, f"Data begins\n{start:%b %Y}",
                    ha="right", va="top", fontsize=7.5, color=INK2)
        ax.set_xlim(x0, x1)
        ax.xaxis.set_major_locator(mdates.YearLocator(3))
        ax.set_title(title, loc="left", color=INK, pad=4)
    fig.subplots_adjust(left=0.055, right=0.99, top=0.86, bottom=0.14, wspace=0.16)
    fig.savefig(path)
    plt.close(fig)


def main() -> None:
    PROC.mkdir(exist_ok=True)
    FIG.mkdir(exist_ok=True)
    d = load_dhs()
    daily = pd.DataFrame({
        "total": d.total_individuals_in_shelter,
        "fwc": d.total_individuals_in_families_with_children_in_shelter_,
        "af": d.individuals_in_adult_families_in_shelter,
        "men": d.single_adult_men_in_shelter,
        "women": d.single_adult_women_in_shelter,
        "children": d.total_children_in_shelter,
        "fwc_households": d.families_with_children_in_shelter,
    })
    daily.to_parquet(PROC / "dhs_daily_unified.parquet")
    monthly = daily.resample("MS").mean()
    drivers = pd.concat([monthly, load_evictions(), load_311()], axis=1).loc["2017":]
    # keep complete months only: the latest month is partial in every source
    drivers = drivers.loc[: monthly.index[-2]]
    # 311 outage: near-zero daily counts Jan 31-Feb 13 and Feb 22-25, 2026
    drivers.loc[OUTAGE_311, "homeless_311"] = float("nan")
    drivers.to_parquet(PROC / "monthly_panel.parquet")

    # numbers quoted in the report
    full = pd.date_range(daily.index.min(), daily.index.max())
    trough = monthly.loc["2021":"2022-06", "total"].idxmin()
    peak = monthly.total.idxmax()
    shares = lambda t: (monthly.loc[t, ["fwc", "af", "men", "women"]] / monthly.loc[t, "total"]).round(3)
    stats = {
        "days": len(daily), "missing_days": len(full.difference(daily.index)),
        "first": str(daily.index.min().date()), "last": str(daily.index.max().date()),
        "trough": str(trough.date()), "trough_n": round(monthly.total[trough]),
        "peak": str(peak.date()), "peak_n": round(monthly.total[peak]),
        "latest": str(monthly.index[-1].date()), "latest_n": round(monthly.total.iloc[-1]),
        "fwc_share_of_rise": round((monthly.fwc[peak] - monthly.fwc[trough])
                                   / (monthly.total[peak] - monthly.total[trough]), 3),
        "shares": {k: shares(k).to_dict() for k in ["2014-01-01", str(trough.date()), str(peak.date()), str(monthly.index[-1].date())]},
        "children_peak": round(monthly.children[peak]),
    }
    # Lead/lag preview: corr(monthly change in family census, driver k months earlier).
    dc = drivers.fwc.diff()
    windows = {
        "evictions_pre": ("residential_evictions", slice("2017", "2020-02")),
        "evictions_post": ("residential_evictions", slice("2022-06", None)),
        "homeless_311": ("homeless_311", slice("2020-06", None)),
    }
    stats["leadlag"] = {
        name: {k: round(dc.loc[w].corr(drivers[col].shift(k).loc[w]), 2) for k in [0, 1, 3, 6, 9, 12]}
        for name, (col, w) in windows.items()
    }
    # Does the DHS Daily Report equal LL79's "DHS-administered facilities"? Are HERRCs outside it?
    ll = load_ll79().join(monthly.total.rename("daily_report"), how="inner")
    ll.to_parquet(PROC / "ll79_vs_daily.parquet")
    both = ll.dropna(subset=["ll79_dhs"])
    hp = ll.herrc.idxmax()
    stats["ll79"] = {
        "months_compared": len(both),
        "max_abs_diff": round((both.ll79_dhs - both.daily_report).abs().max()),
        "herrc_first": str(ll.herrc.first_valid_index().date()),
        "herrc_peak": str(hp.date()), "herrc_peak_n": round(ll.herrc[hp]),
        "combined_at_herrc_peak": round(ll.herrc[hp] + ll.daily_report[hp]),
        "herrc_latest": str(ll.herrc.last_valid_index().date()),
        "herrc_latest_n": round(ll.herrc.dropna().iloc[-1]),
    }
    (PROC / "stats.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps(stats, indent=2))

    fig_census(monthly, FIG / "fig1_census_mix.png")
    fig_drivers(drivers, FIG / "fig2_drivers.png")


if __name__ == "__main__":
    main()
