"""Draw the AWS architecture figure (a redraw of figures/aws_architecture.excalidraw, which needs a
browser to export).

Run: uv run python src/arch_figure.py   (writes figures/fig0_architecture.png)
"""

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from eda import FIG, FIG_W, GRID, INK, INK2, SERIES

BLUE, ORANGE, GREEN, GOLD = SERIES
PALE = {"blue": "#e8f1fb", "orange": "#fdeee6", "green": "#e4f6ef", "gold": "#fdf3dc", "grey": "#f4f3f0"}


def box(ax, x, y, w, h, title, body="", face="white", edge=INK2, lw=0.8, size=8, dashed=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.2", fc=face, ec=edge,
                                lw=lw, ls=(0, (4, 3)) if dashed else "-"))
    ax.text(x + 1.5, y + h - 1.6, title, ha="left", va="top", fontsize=size, fontweight="bold", color=INK)
    if body:
        ax.text(x + 1.5, y + h - 4.9, body, ha="left", va="top", fontsize=size - 1, color=INK2, linespacing=1.35)


def arrow(ax, a, b, label="", side=(0, 0.6), color=INK2, style="-|>"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=9, lw=0.9, color=color, shrinkA=1, shrinkB=1))
    if label:
        mx, my = (a[0] + b[0]) / 2 + side[0], (a[1] + b[1]) / 2 + side[1]
        ax.text(mx, my, label, ha="center", va="bottom", fontsize=6.5, color=INK2, linespacing=1.2)


def main() -> None:
    fig, ax = plt.subplots(figsize=(FIG_W, 4.1), dpi=300)
    ax.set(xlim=(0, 100), ylim=(0, 56))
    ax.axis("off")

    # Outside AWS
    box(ax, 0.5, 30, 17, 16, "NYC Open Data", "Socrata API, 50K-row\npages over HTTPS\n\n+ NOAA weather (CSV)",
        face=PALE["grey"])

    # AWS account
    box(ax, 21, 1, 78.5, 54, "AWS Learner Lab account (us-east-1)", face="none", edge=GRID, lw=1.2, size=7.5)
    ax.text(98.5, 53.4, "IAM LabRole on every instance; instance types above \"large\" denied",
            ha="right", va="top", fontsize=6.5, color=INK2)

    box(ax, 24, 33, 25, 15, "Dev EC2  t3.large",
        "download.py, ingest_311.py\nSpark master :7077 + driver\nDuckDB / pandas analysis\nQuarto report",
        face=PALE["blue"], edge=BLUE)
    box(ax, 24, 3.5, 25, 24, "Spark workers", "", face="white", edge=INK2, dashed=True)
    for i in range(4):
        x, y = 25.3 + (i % 2) * 11.9, 14.5 - (i // 2) * 9.5
        box(ax, x, y, 10.8, 8, f"m5.large #{i + 1}", "2 cores, 4 GB", face=PALE["grey"], size=6.5)

    box(ax, 61, 3.5, 37, 44.5, "S3  dsan6000-bm1262/shelter-lakehouse/", face="white", edge=GOLD, lw=1.0)
    layers = [  # (y, title, body, colour key, edge)
        (34.5, "1  bronze/", "raw JSON, unchanged, one folder per ingest_date\n311: 83 monthly files, 3.2 GB gzipped", "grey", INK2),
        (24.5, "2  warehouse/silver  (Iceberg)", "sr311 23.3M rows, evictions, census, dhs_daily\nMERGE INTO, schema evolution, snapshots", "green", GREEN),
        (14.5, "3  warehouse/gold  (Iceberg)", "district_month: 59 districts x 83 months", "orange", ORANGE),
        (5, "4  gold_export/  runs/", "Parquet copy for DuckDB; metrics per Spark run", "gold", GOLD),
    ]
    for y, title, body, key, edge in layers:
        box(ax, 63, y, 33.5, 8.5, title, body, face=PALE[key], edge=edge, size=7)

    arrow(ax, (17.5, 38), (24, 38), "HTTPS")
    arrow(ax, (49, 44), (61, 44), "upload (boto3)")
    arrow(ax, (61, 37), (49, 37), "read gold", color=BLUE)
    arrow(ax, (36.5, 33), (36.5, 27.5), "tasks", side=(2.6, -2.2))
    arrow(ax, (49, 15.5), (61, 15.5), "s3a: read bronze,\nwrite silver + gold", style="<|-|>")

    fig.subplots_adjust(0, 0, 1, 1)
    fig.savefig(FIG / "fig0_architecture.png")


if __name__ == "__main__":
    main()
