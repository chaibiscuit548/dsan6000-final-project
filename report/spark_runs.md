# Spark cluster runs: 2026-11-30 (notes for the Spark 1-pager)

Raw logs are in `logs/`, and the metrics JSON for each run is in `s3://dsan6000-bm1262/shelter-lakehouse/runs/<app_id>/`.
Screenshots are in `figures/spark/`.

**Setup.** Spark 4.1.4 standalone. The master and driver ran on the dev box (t3.large). Workers were m5.large (2 vCPU, 8 GB, 40 GB gp3), with 4g executor heap and 1g overhead.
Iceberg 1.12.0 (Hadoop catalog on S3) and hadoop-aws 3.4.2.
Input: the full 311 table (erm2-nwe9), 23,320,123 rows, 2020-01 to 2026-11. That is 83 monthly gzipped JSON-lines files, 3.19 GB gz (about 30 GB raw), in `bronze/sr311/ingest_date=2026-11-30/`. The ingest took 59 min, pulling 8 months in parallel from the Open Data API.

| Run | app_id | Workers × cores | 311 load (s) | Whole job (s) | Notes |
|---|---|---|---|---|---|
| 0 | (failed) | 4 × 2 | — | — | 8 GB disks filled during the dedupe shuffle; executors OOM-killed (exit 137) |
| 1 | app-20261130182628-0000 | 4 × 2 = 8 | 314 | 373 | 3.37 GB read, 1.34 GB written, 0.15 GB shuffled, 38.6 executor-min, 308 tasks |
| 2 | app-20261130183326-0001 | 4 × 1 = 4 (`spark.cores.max=4`) | 358 | 419 | 1 task per machine, so each gets a full physical core |
| 3 | app-20261130184743-0004 | 2 × 2 = 4 | 550 | 613 | Half the machines: 1.75× slower on the 311 load |
| 4 | app-20261130184111-0002 | 4 × 2 = 8 | 66 (MERGE) | 91 | Incremental MERGE of a 2026-11 re-pull: 0 changes (pull identical to the first; Open Data refreshes daily) |

**Takeaways for the report**
- Speed tracks the number of machines, not vCPUs. An m5.large's 2 vCPUs are one hyperthreaded physical core. So 8 vCPUs on 4 machines is only 12% faster than 4 vCPUs on 4 machines, but 1.75× faster than 4 vCPUs on 2 machines.
- The fix for run 0 was a design change, not just more hardware. The first load is now an append with `write.distribution-mode=none`. Each input file holds one month, so each task writes one Iceberg partition and no shuffle is needed. Duplicates are checked on `unique_key` alone (0 found). `MERGE INTO` (merge-on-read) handles later incremental loads.
- Output: `silver.sr311` has 23.3M rows in 83 data files (1.33 GB Parquet, partitioned by month). Also `silver.evictions` (125,650), `silver.census_by_district` (5,711), `silver.dhs_daily` (4,781 days; 5 truncated columns renamed via Iceberg schema evolution), and `gold.district_month` (59 districts × 83 months = 4,897 rows). The gold table is also exported to `gold_export/district_month` as Parquet.
- Compute cost: about 1 h of m5.large time in total (about $0.30), plus S3 storage of about 5 GB.
- Spark 4.3 (used in HW7) could not be used: Iceberg has no 4.3 runtime yet. The lab IAM policy blocks instance types above "large".
