"""Spark job: bronze JSON in S3 -> Iceberg silver tables -> gold district-month panel.

Stages (each timed; timings and Spark stage metrics are saved for the Spark report):
  silver_311        23M 311 requests: typed columns, community district; first load appends,
                    later loads MERGE INTO (upsert)
  silver_evictions  residential evictions, deduplicated, by community district
  silver_census     DHS shelter census by community district, one row per district-month
  silver_dhs_daily  citywide daily census: historical file (truncated names) renamed in place
                    with Iceberg schema evolution, then current file merged on date
  gold_panel        district x month panel: 311 signals + evictions + shelter census

Run through scripts/run_lakehouse.sh, which supplies the Iceberg and S3 packages.
Only built-in Spark SQL functions are used (no Python UDFs), so executors never start Python.
"""

import argparse
import datetime as dt
import json
import time
import urllib.request
from contextlib import contextmanager

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

BUCKET = "dsan6000-bm1262"
ROOT = f"s3a://{BUCKET}/shelter-lakehouse"

# 311 Service Requests (erm2-nwe9) fields, from the Open Data column metadata. Read as strings,
# then typed in silver. `location` duplicates latitude/longitude and the computed regions are
# Socrata internals, so neither is kept.
SR311_FIELDS = [
    "unique_key", "created_date", "closed_date", "agency", "agency_name", "complaint_type",
    "descriptor", "descriptor_2", "location_type", "incident_zip", "incident_address",
    "street_name", "cross_street_1", "cross_street_2", "intersection_street_1",
    "intersection_street_2", "address_type", "city", "landmark", "facility_type", "status",
    "due_date", "resolution_description", "resolution_action_updated_date", "community_board",
    "council_district", "police_precinct", "bbl", "borough", "x_coordinate_state_plane",
    "y_coordinate_state_plane", "open_data_channel_type", "park_facility_name", "park_borough",
    "vehicle_type", "taxi_company_borough", "taxi_pick_up_location", "bridge_highway_name",
    "bridge_highway_direction", "road_ramp", "bridge_highway_segment", "latitude", "longitude",
]
SR311_SCHEMA = StructType([StructField(c, StringType()) for c in SR311_FIELDS])
TS = "yyyy-MM-dd'T'HH:mm:ss.SSS"

# Same groupings as the EDA. "Homeless Encampment" became "Encampment" in 2020.
HOMELESS_TYPES = ["Homeless Person Assistance", "Homeless Encampment", "Encampment", "Homeless Street Condition"]

# Borough codes and the number of community districts in each (boro_cd = code * 100 + district).
BOROUGHS = {"MANHATTAN": (1, 12), "BRONX": (2, 12), "BROOKLYN": (3, 18), "QUEENS": (4, 14), "STATEN ISLAND": (5, 3)}

# The historical DHS file cuts off five column names (see the EDA's data-quality table).
DHS_HIST_RENAME = {
    "families_with_children_in": "families_with_children_in_shelter",
    "adults_in_families_with": "adults_in_families_with_children_in_shelter",
    "children_in_families_with": "children_in_families_with_children_in_shelter",
    "total_individuals_in_families": "total_individuals_in_families_with_children_in_shelter_",
    "individuals_in_adult_families": "individuals_in_adult_families_in_shelter",
}

TIMINGS: dict[str, float] = {}
COUNTS: dict[str, int] = {}


@contextmanager
def stage(name: str):
    t0 = time.perf_counter()
    print(f"[{dt.datetime.now():%H:%M:%S}] {name} ...", flush=True)
    yield
    TIMINGS[name] = round(time.perf_counter() - t0, 1)
    print(f"[{dt.datetime.now():%H:%M:%S}] {name} done in {TIMINGS[name]:,.1f}s", flush=True)


def boro_cd(borough: F.Column, district: F.Column) -> F.Column:
    """Standard community-district id (e.g. Queens 13 -> 413); null for parks, airports, blanks."""
    b = F.upper(F.trim(borough))
    d = district.cast("int")
    expr = F.lit(None).cast("int")
    for name, (code, n) in BOROUGHS.items():
        expr = F.when((b == name) & d.between(1, n), F.lit(code * 100) + d).otherwise(expr)
    return expr


def latest_ingest(dataset: str) -> str:
    """Path of the newest ingest_date folder for a bronze dataset."""
    spark = SparkSession.getActiveSession()
    jvm = spark.sparkContext._jvm
    path = jvm.org.apache.hadoop.fs.Path(f"{ROOT}/bronze/{dataset}/")
    fs = path.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
    dirs = sorted(s.getPath().getName() for s in fs.listStatus(path) if s.isDirectory())
    return f"{ROOT}/bronze/{dataset}/{dirs[-1]}"


# ---------------------------------------------------------------- silver


def silver_311(spark: SparkSession, months: list[str] | None, ingest_date: str | None) -> None:
    # Default: the newest pull. A full reload names the full pull's date explicitly, since a later
    # partial re-pull (e.g. one recent month) is newer.
    base = f"{ROOT}/bronze/sr311/ingest_date={ingest_date}" if ingest_date else latest_ingest("sr311")
    paths = [f"{base}/created_month={m}" for m in months] if months else [base]
    raw = spark.read.schema(SR311_SCHEMA).json(paths)

    ts = lambda c: F.to_timestamp(c, TS)
    cb = F.regexp_extract("community_board", r"^0*(\d+) (.+)$", 1)
    cb_boro = F.regexp_extract("community_board", r"^0*(\d+) (.+)$", 2)
    df = (
        raw.select(
            F.col("unique_key").cast("bigint").alias("unique_key"),
            ts("created_date").alias("created_date"),
            ts("closed_date").alias("closed_date"),
            ts("due_date").alias("due_date"),
            ts("resolution_action_updated_date").alias("resolution_action_updated_date"),
            *[c for c in SR311_FIELDS if c not in
              {"unique_key", "created_date", "closed_date", "due_date", "resolution_action_updated_date",
               "x_coordinate_state_plane", "y_coordinate_state_plane", "latitude", "longitude"}],
            *[F.col(c).cast("double").alias(c) for c in
              ["x_coordinate_state_plane", "y_coordinate_state_plane", "latitude", "longitude"]],
        )
        .withColumn("boro_cd", boro_cd(cb_boro, F.when(cb != "", cb)))
        .withColumn("source_file", F.input_file_name())
    )
    df.createOrReplaceTempView("sr311_batch")

    if not spark.catalog.tableExists("lh.silver.sr311"):
        # Initial load: a plain append, no join. Each bronze file holds one created_month, so each
        # task writes one Iceberg partition and no shuffle is needed ('distribution-mode'='none').
        # (The first cluster run hash-shuffled all ~30 GB of raw rows and filled the workers' disks.)
        spark.sql(
            """
            CREATE TABLE lh.silver.sr311
            USING iceberg
            PARTITIONED BY (months(created_date))
            TBLPROPERTIES ('format-version'='2',
                           'write.distribution-mode'='none', 'write.merge.distribution-mode'='none',
                           'write.spark.fanout.enabled'='true',
                           'write.merge.mode'='merge-on-read', 'write.update.mode'='merge-on-read',
                           'write.delete.mode'='merge-on-read')
            AS SELECT * FROM sr311_batch WHERE false
            """
        )
        spark.table("sr311_batch").writeTo("lh.silver.sr311").append()
    else:
        # Incremental load (e.g. a re-pull of recent months): upsert. New requests are inserted; a
        # request whose status changed since the last ingest (e.g. it was closed) replaces the old
        # row, written as merge-on-read delete files rather than rewriting whole data files.
        spark.sql(
            """
            MERGE INTO lh.silver.sr311 t
            USING sr311_batch s
            ON t.unique_key = s.unique_key
            WHEN MATCHED AND (s.resolution_action_updated_date > t.resolution_action_updated_date
                 OR (t.resolution_action_updated_date IS NULL AND s.resolution_action_updated_date IS NOT NULL))
              THEN UPDATE SET *
            WHEN NOT MATCHED THEN INSERT *
            """
        )
    # Check instead of a dedupe window (which would shuffle every full row): reads one column.
    keys = spark.table("lh.silver.sr311").agg(F.count("*").alias("n"), F.count_distinct("unique_key").alias("k")).first()
    COUNTS["silver_311_rows"], COUNTS["silver_311_duplicate_keys"] = keys["n"], keys["n"] - keys["k"]


def silver_evictions(spark: SparkSession) -> None:
    raw = spark.read.option("multiLine", "true").json(latest_ingest("evictions"))
    df = (
        raw.filter(F.col("residential_commercial_ind").isin("Residential", "R"))  # two codings
        .withColumn("executed_date", F.to_date(F.to_timestamp("executed_date", TS)))
        .dropDuplicates(["court_index_number", "docket_number", "eviction_apt_num", "executed_date"])
        .withColumn("boro_cd", boro_cd(F.col("borough"), F.col("community_board")))
        .withColumn("latitude", F.col("latitude").cast("double"))
        .withColumn("longitude", F.col("longitude").cast("double"))
    )
    df.writeTo("lh.silver.evictions").using("iceberg").createOrReplace()
    COUNTS["silver_evictions_rows"] = spark.table("lh.silver.evictions").count()


def silver_census(spark: SparkSession) -> None:
    raw = spark.read.option("multiLine", "true").json(latest_ingest("census_by_district"))
    counts = [c for c in raw.columns if c not in {"report_date", "borough", "community_districts", "census_type"}]
    df = raw.select(
        F.trunc(F.to_timestamp("report_date", TS), "month").alias("month"),
        boro_cd(F.col("borough"), F.col("community_districts")).alias("boro_cd"),
        *[F.col(c).cast("int").alias(c) for c in counts],
    ).withColumn("shelter_individuals", sum(F.coalesce(F.col(c), F.lit(0)) for c in counts))
    df.writeTo("lh.silver.census_by_district").using("iceberg").createOrReplace()
    COUNTS["silver_census_rows"] = spark.table("lh.silver.census_by_district").count()


def silver_dhs_daily(spark: SparkSession) -> None:
    def load(dataset: str) -> DataFrame:
        raw = spark.read.option("multiLine", "true").json(latest_ingest(dataset))
        return raw.select(
            F.to_date(F.to_timestamp("date_of_census", TS)).alias("date_of_census"),
            *[F.col(c).cast("int").alias(c) for c in raw.columns if c != "date_of_census"],
        )

    hist, cur = load("dhs_daily_hist"), load("dhs_daily")
    if not spark.catalog.tableExists("lh.silver.dhs_daily"):
        # Create the table with the historical file's truncated names, then rename the columns in
        # place. Iceberg tracks columns by id, so this is a metadata-only change: no data rewrite.
        hist.writeTo("lh.silver.dhs_daily").using("iceberg").create()
        for old, new in DHS_HIST_RENAME.items():
            spark.sql(f"ALTER TABLE lh.silver.dhs_daily RENAME COLUMN {old} TO {new}")
    hist = hist.withColumnsRenamed(DHS_HIST_RENAME)
    hist.unionByName(cur, allowMissingColumns=True).createOrReplaceTempView("dhs_batch")
    spark.sql(
        """
        MERGE INTO lh.silver.dhs_daily t USING dhs_batch s
        ON t.date_of_census = s.date_of_census
        WHEN MATCHED AND t.total_individuals_in_shelter <> s.total_individuals_in_shelter THEN UPDATE SET *
        WHEN NOT MATCHED THEN INSERT *
        """
    )
    COUNTS["silver_dhs_daily_rows"] = spark.table("lh.silver.dhs_daily").count()


# ---------------------------------------------------------------- gold


def gold_panel(spark: SparkSession) -> None:
    sr = spark.table("lh.silver.sr311").where("boro_cd IS NOT NULL")
    by_311 = sr.groupBy("boro_cd", F.trunc("created_date", "month").alias("month")).agg(
        F.count("*").alias("n_311"),
        F.sum(F.col("complaint_type").isin(HOMELESS_TYPES).cast("int")).alias("n_311_homeless"),
        F.sum((F.col("agency") == "HPD").cast("int")).alias("n_311_hpd_housing"),
        F.sum((F.col("complaint_type") == "HEAT/HOT WATER").cast("int")).alias("n_311_heat"),
        F.sum(F.col("complaint_type").like("Noise%").cast("int")).alias("n_311_noise"),
    )
    ev = (
        spark.table("lh.silver.evictions").where("boro_cd IS NOT NULL")
        .groupBy("boro_cd", F.trunc("executed_date", "month").alias("month"))
        .agg(F.count("*").alias("n_evictions"))
    )
    census = (
        spark.table("lh.silver.census_by_district").where("boro_cd IS NOT NULL")
        .groupBy("boro_cd", "month").agg(F.sum("shelter_individuals").alias("shelter_individuals"))
    )
    # Full grid of the 59 districts x every month, so a district with no events gets zeros, not a gap.
    districts = spark.createDataFrame(
        [(code * 100 + d,) for code, n in BOROUGHS.values() for d in range(1, n + 1)], "boro_cd int"
    )
    bounds = by_311.agg(F.min("month").alias("lo"), F.max("month").alias("hi"))
    months = bounds.select(F.explode(F.sequence("lo", "hi", F.expr("interval 1 month"))).alias("month"))
    panel = (
        districts.crossJoin(months)
        .join(by_311, ["boro_cd", "month"], "left")
        .join(ev, ["boro_cd", "month"], "left")
        .join(census, ["boro_cd", "month"], "left")  # census starts 2018 and has gaps: stays null
        .fillna(0, subset=["n_311", "n_311_homeless", "n_311_hpd_housing", "n_311_heat", "n_311_noise", "n_evictions"])
        .orderBy("boro_cd", "month")
    )
    panel.writeTo("lh.gold.district_month").using("iceberg").createOrReplace()
    # Single Parquet copy for DuckDB/pandas in the final report.
    spark.table("lh.gold.district_month").coalesce(1).write.mode("overwrite").parquet(
        f"{ROOT}/gold_export/district_month"
    )
    COUNTS["gold_district_month_rows"] = spark.table("lh.gold.district_month").count()


# ---------------------------------------------------------------- metrics


def spark_metrics(spark: SparkSession) -> dict:
    """Pull cluster and stage totals from the driver's REST API (what the Spark UI shows)."""
    sc = spark.sparkContext
    base = f"{sc.uiWebUrl}/api/v1/applications/{sc.applicationId}"
    get = lambda p: json.load(urllib.request.urlopen(f"{base}/{p}", timeout=30))
    execs = [e for e in get("executors") if e["id"] != "driver"]
    stages = get("stages?status=complete")
    tot = lambda k: sum(s.get(k, 0) for s in stages)
    return {
        "app_id": sc.applicationId,
        "master": sc.master,
        "spark_version": spark.version,
        "executors": len(execs),
        "executor_cores": sum(e["totalCores"] for e in execs),
        "executor_hosts": sorted({e["hostPort"].split(":")[0] for e in execs}),
        "executor_memory_gb": round(sum(e["maxMemory"] for e in execs) / 2**30, 1),
        "stages": len(stages),
        "tasks": tot("numCompleteTasks"),
        "input_gb": round(tot("inputBytes") / 1e9, 2),
        "shuffle_read_gb": round(tot("shuffleReadBytes") / 1e9, 2),
        "shuffle_write_gb": round(tot("shuffleWriteBytes") / 1e9, 2),
        "output_gb": round(tot("outputBytes") / 1e9, 2),
        "executor_run_time_min": round(tot("executorRunTime") / 60_000, 1),
        "spill_disk_gb": round(tot("diskBytesSpilled") / 1e9, 2),
    }


STAGES = {
    "silver_311": silver_311,
    "silver_evictions": silver_evictions,
    "silver_census": silver_census,
    "silver_dhs_daily": silver_dhs_daily,
    "gold_panel": gold_panel,
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stages", nargs="*", default=list(STAGES), choices=list(STAGES))
    ap.add_argument("--months", nargs="*", help="limit 311 input to these YYYY-MM months (testing)")
    ap.add_argument("--ingest-date", help="311 bronze ingest_date folder to load (default: newest)")
    ap.add_argument("--tag", default="", help="label stored with the run metrics, e.g. '3 workers'")
    a = ap.parse_args()

    spark = SparkSession.builder.appName("shelter-lakehouse").getOrCreate()
    for ns in ("silver", "gold"):
        spark.sql(f"CREATE NAMESPACE IF NOT EXISTS lh.{ns}")

    t0 = time.perf_counter()
    for name in a.stages:
        with stage(name):
            fn = STAGES[name]
            fn(spark, a.months, a.ingest_date) if name == "silver_311" else fn(spark)
    total = round(time.perf_counter() - t0, 1)

    m = spark_metrics(spark)
    run = {"tag": a.tag, "finished": dt.datetime.now().isoformat(timespec="seconds"),
           "months_filter": a.months, "ingest_date": a.ingest_date, "total_s": total, "stage_s": TIMINGS, "rows": COUNTS, **m}
    print(json.dumps(run, indent=2), flush=True)
    warehouse = spark.conf.get("spark.sql.catalog.lh.warehouse")
    runs_dir = warehouse.rsplit("/", 1)[0] + "/runs"
    spark.createDataFrame([(json.dumps(run),)], "value string").coalesce(1).write.mode("overwrite").text(
        f"{runs_dir}/{m['app_id']}"
    )
    spark.stop()


if __name__ == "__main__":
    main()
