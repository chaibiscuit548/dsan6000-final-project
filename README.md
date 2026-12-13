# A Shelter Census That Remembers

DSAN 6000 final project (Bilal Malik). An Apache Iceberg lakehouse on S3 that keeps every version of New York City's homeless shelter census and joins it with 23 million 311 requests, evictions and weather to ask what drives shelter demand.

**Report:** https://chaibiscuit548.github.io/dsan6000-final-project/

- `src/` data download, the Spark + Iceberg job (`spark_lakehouse.py`), analysis for each research question, figures
- `scripts/` start, run and stop the Spark cluster on EC2
- `data/processed/` small results files the report reads; raw downloads are not in the repo (`src/download.py` rebuilds them)
- `report/` earlier milestone reports (EDA, Spark); `presentation/` the slides
- `index.qmd` the final report (Quarto manuscript): `uv run quarto render`
