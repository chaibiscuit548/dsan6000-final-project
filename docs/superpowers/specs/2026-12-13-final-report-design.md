# Final report: Quarto Manuscript on GitHub Pages (design)

Date: 2026-12-13. Approved approach: option B (build the time-travel demo; write the other unbuilt proposal items up as limitations).

## Intent

The DSAN 6000 final report is graded from a URL to an instructor-accessible Quarto Manuscript page. A PDF uploaded on its own loses points. The manuscript has to tell the whole project in one place: research questions 1–3, the Spark + Iceberg pipeline, and the proposal's headline promise, "a shelter census that remembers." The instructor should land on the HTML article and find the PDF under "Other Formats."

## Goals
- One public GitHub repo holding the whole project: code, scripts, small processed data, figures, and the manuscript. The manuscript's page links to the repo, so the code can be graded from the same place.
- `final-project/` becomes the repo root, and the manuscript is the Quarto project there (`project: type: manuscript`, article `index.qmd`).
- Formats: HTML (the landing page) and a Typst PDF in the existing Carlito style. Quarto lists both under "Other Formats."
- Every number in the text is read from saved results files (`data/processed/*.json`), as `report/eda.qmd` already does. The article never reruns Spark or the models. Rendering uses `freeze: auto`.
- A new **time-travel section**: Iceberg snapshots of `silver.dhs_daily` show the census as the lakehouse held it at each load. It also shows the schema evolution (the snapshot from before the renames still has the truncated column names).
- Published with `quarto publish gh-pages` to `https://chaibiscuit548.github.io/<repo>/`.

## Non-goals
- No Quarto dashboard, no rerun of the 311 MERGE, no separate series for the emergency centers (HERRCs), and no day-by-day replay of 2013–2026. Each one goes in Limitations and future work, with a one-line reason.
- No new analysis for Q1–Q3. Their results are final.

## Anti-goals
- Raw data, credentials or `.env` files in the public repo. `data/raw/` holds 74–80 MB JSON files.
- Claude attribution lines in commits.
- Claiming time travel reaches back before the lakehouse existed. DHS overwrote earlier versions, so the snapshots start at the first load on 2026-11-30.
- Any AWS cost beyond a few cents. The demo runs Spark in local mode on the dev box, with no worker cluster.

## Constraints and facts found
- `silver.dhs_daily` currently has 2 snapshots, both from 2026-11-30. Snapshot 1 is the historical file loaded under its old column names. Five metadata-only RENAME commits follow, then snapshot 2 merges in the current file. Later runs merged no changes. Both snapshots come from the same 2026-11-25 pull.
- `silver_dhs_daily()` in `src/spark_lakehouse.py` reads the newest `bronze/dhs_daily/ingest_date=*` folder in S3. MERGE updates a day only when `total_individuals_in_shelter` changed.
- `src/download.py` writes to local `data/raw/<date>/`. The bronze folders in S3 were uploaded separately.
- No `gh` CLI. GitHub over SSH works (account chaibiscuit548). The user creates the empty public repo on github.com.
- Spark 4.1.4 with iceberg-spark-runtime-4.1_2.13:1.12.0 and hadoop-aws:3.4.2, through `scripts/run_lakehouse.sh` (which defaults to `local[2]`).

## Approaches considered (for the unbuilt proposal items)
- **A. Write all of them up as limitations.** No AWS time, but the report's title claim would never be shown.
- **B. Build the time-travel demo only (chosen).** A cheap demo of the core claim. The other items become limitations.
- **C. Build everything (dashboard, MERGE rerun, HERRC series).** The most complete option, but several more days of work.

## Time-travel demo
1. Pull the current DHS daily file (k46n-sa2m) today and upload it to `s3://dsan6000-bm1262/shelter-lakehouse/bronze/dhs_daily/ingest_date=2026-12-13/`. It is about 1.3 MB.
2. Run only the `silver_dhs_daily` stage locally. This adds snapshot 3, with the new days and any days DHS revised.
3. A new script, `src/time_travel.py` (Spark, local), reads `lh.silver.dhs_daily.snapshots` and `.history`, then queries each snapshot with `VERSION AS OF`. For each snapshot it records the commit time, operation, row count, last census date, the latest total, and the column names. It also diffs snapshots 2 and 3 (days added, days revised). Output goes to `data/processed/time_travel.json`, plus a small figure or table.

## Article outline (`index.qmd`)
Abstract · 1 Introduction and questions · 2 Data · 3 Architecture (a diagram plus the four lakehouse layers) · 4 Spark pipeline and scaling · 5 A census that remembers (the time-travel demo) · 6 Q1 population change · 7 Q2 lead–lag · 8 Q3 forecast · 9 Limitations and future work · 10 Conclusion · References (Fadiman 1997; Blumenstock 2018; data sources).
Sources: `report/eda.qmd`, `report/spark.qmd`, `report/spark_runs.md`, the slide notes, `q2_results.json`, `q3_results.json`, and the existing figures.

## Left to the builder
- How to export the Excalidraw architecture diagram, or redraw it (Mermaid or SVG).
- The exact `.gitignore` (exclude at least `data/raw/`, `logs/*.out` if noisy, `.quarto/`, `__pycache__/`, `.venv/`, and the render output).
- Whether to keep `report/eda.qmd` and `report/spark.qmd` as linked milestone PDFs (likely yes, excluded from the manuscript render).
- Repo name. Suggested: `dsan6000-final-project`.
