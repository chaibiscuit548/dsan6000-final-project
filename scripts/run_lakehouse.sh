#!/usr/bin/env bash
# Submit the lakehouse job. Usage:
#   scripts/run_lakehouse.sh [job args...]                       # local[2] on this instance
#   MASTER=spark://<ip>:7077 scripts/run_lakehouse.sh [job args] # standalone cluster
#   WAREHOUSE=s3a://.../_test/warehouse scripts/run_lakehouse.sh --months 2020-02  # test run
#   CORES_MAX=4 ...   # cap the cores the job may take (scaling comparison on one cluster)
#   SCRIPT=src/time_travel.py scripts/run_lakehouse.sh       # another job, same packages and catalog
#
# Spark 4.1.4, not the 4.3.0 used in HW7: Iceberg has no Spark 4.3 runtime yet (1.12.0 tops out
# at Spark 4.1), and the 4.1 runtime fails on Spark 4.3 with IncompatibleClassChangeError.
set -euo pipefail
cd "$(dirname "$0")/.."

SPARK_HOME="${SPARK_HOME:-$HOME/spark-4.1.4-bin-hadoop3}"
MASTER="${MASTER:-local[2]}"
WAREHOUSE="${WAREHOUSE:-s3a://dsan6000-bm1262/shelter-lakehouse/warehouse}"
# m5.large has 8 GB: 4g heap + 1g overhead leaves room for the OS. 5g heap was OOM-killed (exit 137).
EXECUTOR_MEMORY="${EXECUTOR_MEMORY:-4g}"
SHUFFLE_PARTITIONS="${SHUFFLE_PARTITIONS:-48}"
mkdir -p "$HOME/spark-events" logs

export PYSPARK_PYTHON="${PYSPARK_PYTHON:-python3}" PYSPARK_DRIVER_PYTHON="${PYSPARK_DRIVER_PYTHON:-python3}"

"$SPARK_HOME/bin/spark-submit" \
  --master "$MASTER" \
  --packages org.apache.iceberg:iceberg-spark-runtime-4.1_2.13:1.12.0,org.apache.hadoop:hadoop-aws:3.4.2 \
  --driver-memory 3g \
  --executor-memory "$EXECUTOR_MEMORY" \
  --conf spark.executor.memoryOverhead=1g \
  --conf spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions \
  --conf spark.sql.catalog.lh=org.apache.iceberg.spark.SparkCatalog \
  --conf spark.sql.catalog.lh.type=hadoop \
  --conf spark.sql.catalog.lh.warehouse="$WAREHOUSE" \
  --conf spark.hadoop.fs.s3a.aws.credentials.provider=software.amazon.awssdk.auth.credentials.DefaultCredentialsProvider \
  --conf spark.sql.shuffle.partitions="$SHUFFLE_PARTITIONS" \
  ${CORES_MAX:+--conf spark.cores.max=$CORES_MAX} \
  --conf spark.eventLog.enabled=true \
  --conf spark.eventLog.dir="file://$HOME/spark-events" \
  --conf spark.log.level=WARN \
  "${SCRIPT:-src/spark_lakehouse.py}" "$@" 2>&1 | tee "logs/lakehouse_$(date +%Y%m%d_%H%M%S).log"
