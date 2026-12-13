"""Draw the question 3 slide chart from data/processed/q3_results.json.

Run: uv run python src/q3_figure.py
"""

import json

import matplotlib.pyplot as plt

from eda import FIG, INK, INK2, PROC, SERIES

R = json.loads((PROC / "q3_results.json").read_text())["main"]["models"]
ROWS = [  # (model, label, color)
    ("Same as this month", "Same as this month", "#b9b8b3"),
    ("Recent trend + season", "Recent trend + season", SERIES[0]),
    ("+ evictions", "Trend + evictions", "#b9b8b3"),
    ("+ 311 requests", "Trend + 311 requests", "#b9b8b3"),
    ("+ weather", "Trend + weather", "#b9b8b3"),
    ("+ all three", "Trend + all three", "#b9b8b3"),
]

fig, ax = plt.subplots(figsize=(11, 4.4), dpi=220)
pos = [0, 1, 2.5, 3.5, 4.5, 5.5]  # gap between the baselines and the models with drivers
for y, (key, label, color) in zip(pos, ROWS):
    v = R[key]["mae"]
    ax.barh(y, v, height=0.68, color=color)
    ax.text(v + 10, y, f"{v:.0f}", va="center", fontsize=15, color=INK,
            fontweight="bold" if color == SERIES[0] else "normal")
ax.set_yticks(pos, [r[1] for r in ROWS])
ax.invert_yaxis()
ax.set_xlim(0, 960)
ax.set_xticks([])
ax.spines[:].set_visible(False)
ax.tick_params(axis="y", length=0, labelsize=15, labelcolor=INK)
ax.set_title("Average error of a one-month-ahead forecast (people)", loc="left", fontsize=15, color=INK, pad=10)
fig.text(0.215, 0.025, "People in families with children, forecast each month from January 2023 to October 2026. "
         "Lower is better.", fontsize=11, color=INK2)
fig.subplots_adjust(left=0.215, right=0.99, top=0.9, bottom=0.09)
fig.savefig(FIG / "q3_forecast.png")
