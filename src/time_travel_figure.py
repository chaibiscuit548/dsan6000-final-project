"""Draw the commit history of silver.dhs_daily from data/processed/time_travel.json.

Run: uv run python src/time_travel_figure.py   (writes figures/fig5_time_travel.png)
"""

import datetime as dt
import json

import matplotlib.pyplot as plt

from eda import FIG, FIG_W, GRID, INK, INK2, PROC, SERIES


def label(snap: dict, first: bool) -> str:
    end = dt.date.fromisoformat(snap["last_date"]).strftime("%b %-d, %Y")
    what = "Create from historical file" if first else "MERGE current file"
    return f"{what}\n{snap['rows']:,} days, through {end}\nlatest total {snap['last_total']:,}"


def main() -> None:
    T = json.loads((PROC / "time_travel.json").read_text())
    snaps = {s["snapshot_id"]: s for s in T["snapshots"]}
    log = T["metadata_log"]

    fig, ax = plt.subplots(figsize=(FIG_W, 1.9), dpi=300)
    # Commits on the same day sit one unit apart; a later day starts after a gap and a dashed break.
    days = [e["timestamp"][:10] for e in log]
    xs, x = [], 0.0
    for i, d in enumerate(days):
        if i:
            x += 1 if d == days[i - 1] else 2.6
        xs.append(x)
    ax.plot(xs, [0] * len(xs), color=GRID, lw=1.5, zorder=1)
    seen = set()
    for x, e in zip(xs, log):
        sid = e["snapshot_id"]
        new = sid not in seen
        seen.add(sid)
        if new:
            ax.scatter(x, 0, s=55, color=SERIES[0], zorder=3)
            ax.text(x, 0.3, label(snaps[sid], first=len(seen) == 1), ha="center", va="bottom", fontsize=6.5,
                    color=INK, linespacing=1.3)
        else:
            ax.scatter(x, 0, s=40, facecolor="white", edgecolor=SERIES[0], lw=1.2, zorder=3)
        ax.text(x, -0.25, e["file"].split(".")[0], ha="center", va="top", fontsize=6.5, color=INK2)

    renames = [x for i, x in enumerate(xs) if i and log[i]["snapshot_id"] == log[i - 1]["snapshot_id"]]
    if renames:
        ax.text((renames[0] + renames[-1]) / 2, -0.7, f"{len(renames)} column renames (metadata only, no new snapshot)",
                ha="center", va="top", fontsize=6.5, color=INK2)
    for d in dict.fromkeys(days):
        group = [x for x, dd in zip(xs, days) if dd == d]
        ax.text((group[0] + group[-1]) / 2, 1.55, dt.date.fromisoformat(d).strftime("%B %-d, %Y"), ha="center",
                fontsize=7, color=INK2, fontweight="bold")
    for i in range(1, len(xs)):
        if days[i] != days[i - 1]:
            ax.axvline((xs[i] + xs[i - 1]) / 2, color=INK2, lw=0.6, ls=(0, (3, 3)))

    ax.set(xlim=(xs[0] - 1.2, xs[-1] + 1.2), ylim=(-1.05, 1.8))
    ax.axis("off")
    fig.subplots_adjust(0.01, 0.01, 0.99, 0.99)
    fig.savefig(FIG / "fig5_time_travel.png")


if __name__ == "__main__":
    main()
