# Databricks notebook source
# MAGIC %md
# MAGIC # 01 — Bronze Ingestion (`workspace.mydatahub.bronze_daily_logs`)
# MAGIC
# MAGIC **Layer:** Bronze (Raw + Ingestion Metadata)
# MAGIC
# MAGIC **Goal:** Read raw daily JSON files from Unity Catalog Volume `/Volumes/workspace/mydatahub/raw_landing/`,
# MAGIC attach lineage/audit metadata (`_source_file`, `_file_modified_at`, `_ingested_at`, `_batch_id`),
# MAGIC and append unseen file snapshots into the Delta table `workspace.mydatahub.bronze_daily_logs`.
# MAGIC
# MAGIC **Why Bronze does NOT validate or clean business values:**
# MAGIC Bronze is your immutable raw landing archive inside the Lakehouse. Even if a file has bad ranges
# MAGIC (e.g., `mood = 9`), Bronze keeps the raw payload intact so Silver can quarantine/reprocess it later
# MAGIC without re-ingesting from external sources.

# COMMAND ----------

import uuid
from pyspark.sql import functions as F

# Configuration
CATALOG = "workspace"
SCHEMA = "mydatahub"
RAW_VOLUME_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/raw_landing/*.json"
BRONZE_TABLE = f"{CATALOG}.{SCHEMA}.bronze_daily_logs"

BATCH_ID = str(uuid.uuid4())
print(f"Starting Bronze ingestion | batch_id={BATCH_ID}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1: Ensure Target Schema Exists & Read Raw JSON
# MAGIC
# MAGIC - `multiLine=true` is required because our JSON files are pretty-printed across multiple lines.
# MAGIC - `_metadata.file_path` and `_metadata.file_modification_time` are Unity Catalog / Serverless-safe
# MAGIC   alternatives to the legacy `input_file_name()` function.

# COMMAND ----------

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")

raw_df = (
    spark.read
    .option("multiLine", "true")
    .json(RAW_VOLUME_PATH)
    .select(
        "*",
        F.col("_metadata.file_path").alias("_source_file"),
        F.col("_metadata.file_modification_time").alias("_file_modified_at"),
    )
    .withColumn("_ingested_at", F.current_timestamp())
    .withColumn("_batch_id", F.lit(BATCH_ID))
)

print(f"Raw records discovered: {raw_df.count()}")
raw_df.printSchema()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2: Incremental File Filtering (Prevent Duplicate File Appends)
# MAGIC
# MAGIC If `bronze_daily_logs` already exists, use a `left_anti` join on `(_source_file, _file_modified_at)`
# MAGIC so re-running this notebook skips untouched files while still capturing newly added or modified files.

# COMMAND ----------

if spark.catalog.tableExists(BRONZE_TABLE):
    existing_files_df = (
        spark.table(BRONZE_TABLE)
        .select("_source_file", "_file_modified_at")
        .distinct()
    )
    new_records_df = raw_df.join(
        existing_files_df,
        on=["_source_file", "_file_modified_at"],
        how="left_anti",
    )
else:
    new_records_df = raw_df

new_count = new_records_df.count()
print(f"New or updated records to ingest: {new_count}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3: Write to Bronze Delta Table (with Schema Evolution)
# MAGIC
# MAGIC `mergeSchema=true` lets Bronze safely accept new optional JSON fields without failing ingestion.

# COMMAND ----------

if new_count > 0:
    (
        new_records_df.write
        .format("delta")
        .mode("append")
        .option("mergeSchema", "true")
        .saveAsTable(BRONZE_TABLE)
    )
    print(f"Appended {new_count} record(s) to {BRONZE_TABLE}")
else:
    print(f"No new files to append to {BRONZE_TABLE}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4: Verify Delta Table & Transaction History

# COMMAND ----------

display(spark.table(BRONZE_TABLE))

# COMMAND ----------

# MAGIC %sql
# MAGIC DESCRIBE HISTORY workspace.mydatahub.bronze_daily_logs;
