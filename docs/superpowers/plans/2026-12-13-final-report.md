# Final Report (Quarto Manuscript on GitHub Pages) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publish the DSAN 6000 final report as a Quarto Manuscript (HTML + Typst PDF) from a public GitHub repo holding the whole project, with a new Iceberg time-travel section.

**Architecture:** `final-project/` becomes a git repo and a Quarto manuscript project, with the article in `index.qmd`. The article reads every number from `data/processed/*.json`, and nothing reruns at render time (`freeze: auto`). One small local-mode Spark job adds a third snapshot to `silver.dhs_daily`. `src/time_travel.py` then reads the snapshots into `data/processed/time_travel.json`.

**Tech Stack:** Quarto 1.11.9 (manuscript, Typst), Python 3.14 via uv (pandas, matplotlib, pytest), Spark 4.1.4 + Iceberg 1.12.0 (local[2]), git over SSH, GitHub Pages.

**Spec:** `docs/superpowers/specs/2026-12-13-final-report-design.md`

## Global Constraints
- Commit messages are plain, with no Co-Authored-By or other Claude attribution (user rule).
- Nothing under `data/raw/`, `data/weather/`, `logs/`, `.venv/`, `.quarto/`, `__pycache__/` or the render output goes in the repo. The logs hold cluster IPs, and their contents are already summarized in `report/spark_runs.md`.
- No file over 50 MB in git. No credentials, AWS account IDs or ARNs.
- AWS: no worker cluster. The only S3 write is the about 1.3 MB bronze DHS pull plus Iceberg metadata. Spark runs on `local[2]` through `scripts/run_lakehouse.sh`.
- Spark 4.1.4 (`~/spark-4.1.4-bin-hadoop3`), iceberg-spark-runtime-4.1_2.13:1.12.0, hadoop-aws:3.4.2. Do not use Spark 4.3.
- Typst PDF keeps the existing style: Carlito font from `fonts/`, us-letter.
- Text voice matches `report/eda.qmd`: plain, first person, short sentences, numbers rounded in prose.
- Time-travel claims start at the first lakehouse load (2026-11-30). Nothing earlier is recoverable.

## Review Focus
1. **The PDF render breaks on HTML-only content.** Raw `{=typst}` blocks, figure layouts and callouts must render in both formats. Task 5 checks both outputs.
2. **Figure and data paths.** `index.qmd` sits at the repo root, while the old reports used `../figures`. Every path must resolve from the root. Task 5 checks the rendered HTML for broken images.
3. **The public repo leaks something.** An IP, account ID or subnet/security-group ID in `scripts/` or `src/`. Task 1 greps for these before the first commit.
4. **Time travel on a snapshot from before the renames.** Iceberg should return the old column names (`families_with_children_in`). If Spark gives the current schema instead, the text must not claim otherwise. Task 3 records the columns that were actually returned.
5. **GitHub Pages 404.** This happens if Pages isn't served from `gh-pages` or the site needs a base path. Task 7 checks the live URL with curl, including the PDF link.

---

### Task 1: Git repo and public-safe file set

**Files:**
- Create: `.gitignore`, `README.md` (5–10 lines: what the project is, how to rebuild, a link to the report)
- Remove from tracking (not from disk): nothing is tracked yet

- [ ] **Step 1:** `git init -b main`. Write `.gitignore` with: `data/raw/`, `data/weather/`, `logs/`, `.venv/`, `.quarto/`, `**/.quarto/`, `__pycache__/`, `_manuscript/`, `*.pyc`, `.env`, `*.ipynb_checkpoints`.
- [ ] **Step 2:** Run the leak scan over what would be committed:
  `git add -n . | sed "s/^add '//;s/'$//" | xargs grep -I -l -E 'AKIA|arn:aws|[0-9]{12}|sg-[0-9a-f]{8,}|subnet-[0-9a-f]{8,}|(10|172|192)\.[0-9]+\.[0-9]+\.[0-9]+'`
  Expected: no hits, or only hits you have checked and judged safe. Replace any real ID in `scripts/*.sh` with a lookup or an env var before continuing.
- [ ] **Step 3:** Size check: `git add -n . | sed "s/^add '//;s/'$//" | xargs du -k | sort -n | tail -3`. Expected: the largest file is under 50,000 KB.
- [ ] **Step 4:** Commit: `git add . && git commit -m "Initial commit: shelter lakehouse project"`

### Task 2: New DHS pull and third snapshot

**Interfaces:**
- Produces: S3 `bronze/dhs_daily/ingest_date=2026-12-13/dhs_daily.json`, and snapshot 3 in `lh.silver.dhs_daily`.

- [ ] **Step 1:** Pull only `dhs_daily` into `data/raw/2026-12-13/`, reusing `fetch_all` and the `DATASETS["dhs_daily"]` entry from `src/download.py`: `uv run python -c "..."` or a `--only` flag added to `download.py` (`--only NAME [NAME ...]`, default all). Expected: the row count printed is at least the 2026-11-25 count.
- [ ] **Step 2:** Upload the file: `aws s3 cp data/raw/2026-12-13/dhs_daily.json s3://dsan6000-bm1262/shelter-lakehouse/bronze/dhs_daily/ingest_date=2026-12-13/dhs_daily.json`. Use the same file name the 2026-11-25 folder uses: check with `aws s3 ls` first.
- [ ] **Step 3:** `scripts/run_lakehouse.sh --stages silver_dhs_daily --tag "time-travel refresh"`. Expected: the log shows `silver_dhs_daily_rows` greater than 4,781 (new days since 2026-11-24).
- [ ] **Step 4:** Commit the `download.py` change, if there was one: `git commit -m "download.py: --only flag" -- src/download.py`

### Task 3: `src/time_travel.py` and `data/processed/time_travel.json`

**Files:**
- Create: `src/time_travel.py`, `tests/test_time_travel.py`, `scripts/run_time_travel.sh` (a copy of the spark-submit flags in `run_lakehouse.sh` that runs `src/time_travel.py`; or generalize `run_lakehouse.sh` with `SCRIPT=${SCRIPT:-src/spark_lakehouse.py}`. Prefer the generalization)
- Modify: `pyproject.toml` (add `pytest` as a dev dependency)

**Interfaces:**
- Produces: `diff_snapshots(old: pd.DataFrame, new: pd.DataFrame, key: str = "date_of_census", value: str = "total_individuals_in_shelter") -> dict` with keys `added_days: int`, `first_added: str | None`, `last_added: str | None` (ISO dates), `removed_days: int`, `revised: list[dict]` (each `{"date": str, "old": int, "new": int}`).
- Produces: `data/processed/time_travel.json`:
  `{"table": "silver.dhs_daily", "snapshots": [{"snapshot_id": int, "committed_at": str, "operation": str, "rows": int, "first_date": str, "last_date": str, "last_total": int, "columns": [str]}], "metadata_log": [{"timestamp": str, "file": str, "snapshot_id": int | null}], "diff_latest": {...diff_snapshots output, plus "from_snapshot", "to_snapshot"}}`

- [ ] **Step 1: Write the failing tests** in `tests/test_time_travel.py` (pure pandas, no Spark):
  - `test_added_days`: old has 2024-01-01..03, new has ..05 → `added_days == 2`, `first_added == "2024-01-04"`, `last_added == "2024-01-05"`, `revised == []`.
  - `test_revised_day`: same dates, and 2024-01-02 goes from 100 to 105 → `revised == [{"date": "2024-01-02", "old": 100, "new": 105}]`, `added_days == 0`.
  - `test_no_change`: identical frames → `added_days == 0`, `removed_days == 0`, `revised == []`, `first_added is None`.
- [ ] **Step 2:** `uv run pytest tests/test_time_travel.py -v`. Expected: FAIL (import error).
- [ ] **Step 3:** Implement `diff_snapshots` in `src/time_travel.py`. Import pyspark only inside `main()`, so the tests don't need Spark.
- [ ] **Step 4:** Run the tests again. Expected: 3 passed.
- [ ] **Step 5:** Implement `main()`. It reads `lh.silver.dhs_daily.snapshots` and `lh.silver.dhs_daily.metadata_log_entries`, and for each snapshot runs `spark.read.option("snapshot-id", id).table("lh.silver.dhs_daily")`. From each read it records `columns` exactly as Spark returns them (Review Focus 4), plus the row count, the first and last date, and the last total. It runs `diff_snapshots` on the last two snapshots (converted with `toPandas()`; about 5K rows) and writes the JSON.
- [ ] **Step 6:** Run it locally: `SCRIPT=src/time_travel.py scripts/run_lakehouse.sh`. Expected: the JSON has 3 snapshots. Snapshot 1's `columns` include the truncated historical names; if they don't, note that in the JSON as `"snapshot_schema": false` and keep going. `diff_latest.added_days` is at least 1.
- [ ] **Step 7:** Commit: `git add src/time_travel.py tests/ scripts/run_lakehouse.sh pyproject.toml uv.lock data/processed/time_travel.json && git commit -m "Time travel over silver.dhs_daily snapshots"`

### Task 4: Figures for the new sections

**Files:**
- Create: `src/arch_figure.py` → `figures/fig0_architecture.png` (four boxes left to right, matching the proposal: 1 OLTP source → 2 Bronze (S3) → 3 Silver (Spark + Iceberg) → 4 Gold + reports; the same palette as `src/q2_figure.py`, 300 dpi). Node isn't installed, so the `.excalidraw` file can't be exported. Redraw it instead.
- Create: `src/time_travel_figure.py` → `figures/fig5_time_travel.png`. A timeline of the commits from `metadata_log` (snapshot commits as filled dots, metadata-only renames as hollow dots), each labeled with its row count or rename.

- [ ] **Step 1:** Write both scripts and run them: `uv run python src/arch_figure.py && uv run python src/time_travel_figure.py`. Expected: both PNGs exist. Open them with the Read tool and check that labels don't overlap.
- [ ] **Step 2:** Commit: `git commit -m "Architecture and time-travel figures" -- src/arch_figure.py src/time_travel_figure.py figures/fig0_architecture.png figures/fig5_time_travel.png`

### Task 5: Manuscript scaffold that renders in both formats

**Files:**
- Modify: `_quarto.yml`
- Create: `index.qmd`, `references.bib`

- [ ] **Step 1:** `_quarto.yml`:
  ```yaml
  project:
    type: manuscript
    render: [index.qmd]
    resources: [report/eda.pdf, report/spark.pdf]
  manuscript:
    article: index.qmd
    code-links: [repo]
  execute:
    freeze: auto
    echo: false
  format:
    html:
      toc: true
      comments: false
    typst:
      papersize: us-letter
      fontsize: 10pt
      mainfont: Carlito
      font-paths: fonts
  bibliography: references.bib
  ```
  Also add `repo-url: https://github.com/chaibiscuit548/dsan6000-final-project` under `website` if Quarto needs it for code links (check by rendering).
- [ ] **Step 2:** `index.qmd`: front matter (title "A Shelter Census That Remembers", author Bilal Malik, date, abstract placeholder), a Python setup cell that loads `stats.json`, `q2_results.json`, `q3_results.json`, `time_travel.json` and `presentation/slide_data.json`, and the headings from the spec outline with one placeholder line each. Add `references.bib` with Fadiman 1997, Blumenstock 2018 (Nature 557:41–42), and NYC Open Data entries for k46n-sa2m, dwrg-kzni, veav-vj3r, erm2-nwe9, 6z8x-wfk4, jiwc-ncpi, plus NOAA GHCN-Daily USW00094728.
- [ ] **Step 3:** `uv run quarto render`. Expected: `_manuscript/index.html` and `_manuscript/index.pdf` exist, and `grep -c 'index.pdf' _manuscript/index.html` is at least 1 (the Other Formats link).
- [ ] **Step 4:** Commit: `git add _quarto.yml index.qmd references.bib _freeze && git commit -m "Quarto manuscript scaffold"`

### Task 6: Write the article

Sources per section: Intro and Data from `report/eda.qmd` and the proposal; Architecture and Spark from `report/spark.qmd` and `report/spark_runs.md`; Time travel from `time_travel.json`; Q1 from `eda.qmd`; Q2 and Q3 from the JSON results and slide notes 6–7; Limitations from the spec's non-goals, the EDA data-quality table and slide 7.

- [ ] **Step 1:** Sections 1–4 (Intro, Data with a dataset table, Architecture with `fig0`, Spark with `fig3`/`fig4` and the scaling table). Every number comes from inline Python, except values that exist only in `spark_runs.md`. Those may be typed in as literals; cite the file in a comment.
- [ ] **Step 2:** Section 5, time travel. A query example (`VERSION AS OF`), the snapshot table generated from `time_travel.json`, `fig5`, and what changed between the last two snapshots (days added, any revisions). State the start-date limit.
- [ ] **Step 3:** Sections 6–8 (Q1 with `fig1`; Q2 with `q2_leadlag.png`, the main joint p-values and the June–July 2021 robustness result; Q3 with `q3_forecast.png`, the MAE table and the two period splits).
- [ ] **Step 4:** Sections 9–10 and the abstract (about 150 words). Limitations names each item left unbuilt (dashboard, 311 MERGE rerun, HERRC series, day-by-day replay) with a reason. Link the milestone PDFs `report/eda.pdf` and `report/spark.pdf`.
- [ ] **Step 5:** `uv run quarto render`, then check: (a) `grep -o 'src="[^"]*"' _manuscript/index.html` gives paths that all exist under `_manuscript/`; (b) open the PDF pages with the Read tool and check that the figures appear and no table runs off the page; (c) `grep -n -E '\b[0-9]{3,}\b' index.qmd` turns up no hard-coded result numbers outside code cells and the allowed `spark_runs.md` literals.
- [ ] **Step 6:** Run the humanizer skill over the prose and apply its fixes. Re-render.
- [ ] **Step 7:** Commit: `git commit -am "Write final report" && git add _freeze && git commit -m "Freeze render outputs"`

### Task 7: Publish to GitHub Pages

- [ ] **Step 1 (user):** Create an empty **public** repo `chaibiscuit548/dsan6000-final-project` on github.com, with no README.
- [ ] **Step 2:** `git remote add origin git@github.com:chaibiscuit548/dsan6000-final-project.git && git push -u origin main`
- [ ] **Step 3:** `uv run quarto publish gh-pages --no-prompt`. Expected: it ends by printing the github.io URL.
- [ ] **Step 4 (user, if needed):** In repo Settings → Pages, set the source to branch `gh-pages` / root.
- [ ] **Step 5:** `curl -s -o /dev/null -w '%{http_code}' https://chaibiscuit548.github.io/dsan6000-final-project/` and the same for `/index.pdf` (or whatever path the Other Formats link uses). Expected: 200 for both. Then hand the URL to the user for Canvas.
