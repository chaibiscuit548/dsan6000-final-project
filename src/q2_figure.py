"""Draw the question 2 slide chart from data/processed/q2_results.json.

Run: uv run python src/q2_figure.py
"""

import json

import matplotlib.pyplot as plt

from eda import FIG, GRID, INK, INK2, PROC, SERIES

R = json.loads((PROC / "q2_results.json").read_text())
PANELS = [
    ("After 10 more evictions in a month", "evictions", [("main_evictions", "All months", SERIES[0], "o")]),
    ("After 100 more 311 homelessness requests", "homeless_311", [("main_311", "All months", SERIES[0], "o")]),
]

fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), dpi=220, sharey=True)
for ax, (title, x, series) in zip(axes, PANELS):
    ax.axhline(0, color=INK2, lw=1)
    for i, (key, label, color, marker) in enumerate(series):
        lags = R[key]["drivers"][x]["lags"]
        off = (i - (len(series) - 1) / 2) * 0.22
        for k, v in lags.items():
            ax.plot([int(k) + off] * 2, [v["lo"], v["hi"]], color=color, lw=2, solid_capstyle="round")
        ax.plot([int(k) + off for k in lags], [v["b"] for v in lags.values()], marker, ms=8, color=color,
                mec="white", mew=1.2, label=label, zorder=3)
    if len(series) > 1:
        ax.legend(loc="upper left", fontsize=12, frameon=False, ncol=2, handletextpad=0.2, columnspacing=1)
    ax.set_title(title, loc="left", fontsize=15, color=INK, pad=10)
    ax.set_xlabel("Months later", fontsize=13, color=INK2)
    ax.set_xticks(range(1, 7))
    ax.spines[["top", "right", "left", "bottom"]].set_visible(False)
    ax.tick_params(colors=INK2, labelsize=13, length=0)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:+.0f}".replace("-", "\u2212") if v else "0")
axes[0].set_ylabel("Change in people in shelter", fontsize=13, color=INK2)
axes[0].set_ylim(-15, 15)
fig.text(0.075, 0.015, "Estimated change in the same community district. Lines show 95% confidence intervals.", fontsize=11, color=INK2)
fig.subplots_adjust(left=0.075, right=0.99, top=0.9, bottom=0.2, wspace=0.06)
fig.savefig(FIG / "q2_leadlag.png")
