# Databricks notebook source
# MAGIC %md
# MAGIC # 02 — Silver Transformation, DQ & Quarantine
# MAGIC
# MAGIC **Source:** `workspace.mydatahub.bronze_daily_logs`
# MAGIC **Targets:**
# MAGIC - `workspace.mydatahub.silver_daily_logs` (clean, deduplicated, upserted via `MERGE INTO`)
# MAGIC - `workspace.mydatahub.quarantine_daily_logs` (failed DQ records with error reasons)

# COMMAND ----------

from pyspark.sql import functions as F
from pyspark.sql.window import Window

CATALOG = "workspace"
SCHEMA = "mydatahub"
BRONZE_TABLE = f"{CATALOG}.{SCHEMA}.bronze_daily_logs"
SILVER_TABLE = f"{CATALOG}.{SCHEMA}.silver_daily_logs"
QUARANTINE_TABLE = f"{CATALOG}.{SCHEMA}.quarantine_daily_logs"

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1: Read Bronze & Flatten Nested Structs Safely
# MAGIC
# MAGIC Use `try_to_date` / `try_cast` because Databricks Serverless enables ANSI SQL mode,
# MAGIC which throws runtime exceptions on normal `cast()` failures instead of returning `NULL`.

# COMMAND ----------

bronze_df = spark.table(BRONZE_TABLE)

flat_df = bronze_df.select(
    F.lit(1).cast("bigint").alias("user_id"),
    F.col("log_date").cast("string").alias("_raw_log_date"),
    F.expr("try_to_date(log_date, 'yyyy-MM-dd')").alias("log_date"),
    # personal
    F.col("personal.wake_up_time").cast("string").alias("wake_up_time"),
    F.col("personal.sleep_time").cast("string").alias("sleep_time"),
    F.expr("try_cast(personal.mood as int)").alias("mood"),
    F.col("personal.special_note").cast("string").alias("special_note"),
    # office
    F.expr("try_cast(office.hours_worked as double)").alias("hours_worked"),
    F.col("office.main_work_completed").cast("string").alias("main_work_completed"),
    F.col("office.office_learnings").cast("string").alias("office_learnings"),
    # learning
    F.col("learning.topic_learned").cast("string").alias("topic_learned"),
    F.expr("try_cast(learning.study_hours as double)").alias("study_hours"),
    F.col("learning.project_progress").cast("string").alias("project_progress"),
    # finance
    F.expr("try_cast(finance.daily_expense as double)").alias("daily_expense"),
    F.expr("try_cast(finance.income_received as double)").alias("income_received"),
    # food
    F.col("food.breakfast").cast("string").alias("breakfast"),
    F.col("food.lunch").cast("string").alias("lunch"),
    F.col("food.dinner").cast("string").alias("dinner"),
    F.expr("try_cast(food.tea_coffee_count as int)").alias("tea_coffee_count"),
    # habits
    F.coalesce(F.col("habits.bath_taken").cast("boolean"), F.lit(False)).alias("bath_taken"),
    F.coalesce(F.col("habits.hair_washed").cast("boolean"), F.lit(False)).alias("hair_washed"),
    F.coalesce(F.col("habits.hair_oil_applied").cast("boolean"), F.lit(False)).alias("hair_oil_applied"),
    F.coalesce(F.col("habits.exercise_done").cast("boolean"), F.lit(False)).alias("exercise_done"),
    F.expr("try_cast(habits.pushups as int)").alias("pushups"),
    F.expr("try_cast(habits.reading_pages as int)").alias("reading_pages"),
    # bronze lineage
    F.col("_source_file"),
    F.col("_file_modified_at"),
    F.col("_ingested_at").alias("_bronze_ingested_at"),
    F.col("_batch_id"),
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2: Window Deduplication (Latest Snapshot per Day)
# MAGIC
# MAGIC Partition by `(user_id, coalesce(log_date, _source_file))` so valid dates deduplicate to
# MAGIC one row per day while different files with invalid (`NULL`) dates stay isolated for Quarantine.

# COMMAND ----------

dedup_window = Window.partitionBy(
    "user_id",
    F.coalesce(F.col("log_date").cast("string"), F.col("_source_file")),
).orderBy(
    F.col("_file_modified_at").desc(),
    F.col("_bronze_ingested_at").desc(),
)

dedup_df = (
    flat_df
    .withColumn("_rn", F.row_number().over(dedup_window))
    .filter(F.col("_rn") == 1)
    .drop("_rn")
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3: Data Quality Checks & Quarantine Split
# MAGIC
# MAGIC Collect every rule violation into `_dq_errors` (aligned with `etl/validation/daily_validation.py`
# MAGIC and PostgreSQL `CHECK` constraints). Note: `df.cache()` is omitted because Serverless compute
# MAGIC does not support manual DataFrame caching.

# COMMAND ----------

TIME_REGEX = r"^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$"

dq_rules = [
    F.when(
        F.col("log_date").isNull(),
        F.concat(F.lit("log_date must be valid YYYY-MM-DD, got: "), F.coalesce(F.col("_raw_log_date"), F.lit("NULL"))),
    ),
    F.when(
        F.col("wake_up_time").isNotNull() & ~F.col("wake_up_time").rlike(TIME_REGEX),
        F.concat(F.lit("wake_up_time invalid: "), F.col("wake_up_time")),
    ),
    F.when(
        F.col("sleep_time").isNotNull() & ~F.col("sleep_time").rlike(TIME_REGEX),
        F.concat(F.lit("sleep_time invalid: "), F.col("sleep_time")),
    ),
    F.when(
        F.col("mood").isNotNull() & ((F.col("mood") < 1) | (F.col("mood") > 5)),
        F.concat(F.lit("personal.mood must be 1..5, got: "), F.col("mood").cast("string")),
    ),
    F.when(
        F.col("hours_worked").isNotNull() & ((F.col("hours_worked") < 0) | (F.col("hours_worked") > 24)),
        F.concat(F.lit("office.hours_worked must be 0..24, got: "), F.col("hours_worked").cast("string")),
    ),
    F.when(
        F.col("study_hours").isNotNull() & ((F.col("study_hours") < 0) | (F.col("study_hours") > 24)),
        F.concat(F.lit("learning.study_hours must be 0..24, got: "), F.col("study_hours").cast("string")),
    ),
    F.when(
        F.col("daily_expense").isNotNull() & (F.col("daily_expense") < 0),
        F.concat(F.lit("finance.daily_expense cannot be negative, got: "), F.col("daily_expense").cast("string")),
    ),
    F.when(
        F.col("income_received").isNotNull() & (F.col("income_received") < 0),
        F.concat(F.lit("finance.income_received cannot be negative, got: "), F.col("income_received").cast("string")),
    ),
    F.when(
        F.col("tea_coffee_count").isNotNull() & ((F.col("tea_coffee_count") < 0) | (F.col("tea_coffee_count") > 20)),
        F.concat(F.lit("food.tea_coffee_count must be 0..20, got: "), F.col("tea_coffee_count").cast("string")),
    ),
    F.when(
        F.col("pushups").isNotNull() & ((F.col("pushups") < 0) | (F.col("pushups") > 1000)),
        F.concat(F.lit("habits.pushups must be 0..1000, got: "), F.col("pushups").cast("string")),
    ),
    F.when(
        F.col("reading_pages").isNotNull() & ((F.col("reading_pages") < 0) | (F.col("reading_pages") > 10000)),
        F.concat(F.lit("habits.reading_pages must be 0..10000, got: "), F.col("reading_pages").cast("string")),
    ),
]

checked_df = dedup_df.withColumn("_dq_errors", F.array_compact(F.array(*dq_rules)))

valid_df = (
    checked_df
    .filter(F.size("_dq_errors") == 0)
    .drop("_dq_errors", "_raw_log_date")
    .withColumn("_silver_updated_at", F.current_timestamp())
)

quarantine_df = (
    checked_df
    .filter(F.size("_dq_errors") > 0)
    .withColumn("_dq_error_message", F.concat_ws("; ", F.col("_dq_errors")))
    .withColumn("_quarantined_at", F.current_timestamp())
)

print(f"Valid Silver candidates: {valid_df.count()}")
print(f"Quarantined records:     {quarantine_df.count()}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4: Idempotent Upserts via Delta `MERGE INTO`
# MAGIC
# MAGIC - Valid records merge into `silver_daily_logs` on `(user_id, log_date)`.
# MAGIC - Failed records merge into `quarantine_daily_logs` on `(_source_file, _file_modified_at)` so reruns do not duplicate quarantined rows.

# COMMAND ----------

valid_df.createOrReplaceTempView("silver_staging")

if not spark.catalog.tableExists(SILVER_TABLE):
    valid_df.write.format("delta").saveAsTable(SILVER_TABLE)
else:
    spark.sql(f"""
        MERGE INTO {SILVER_TABLE} AS target
        USING silver_staging AS source
        ON target.user_id = source.user_id
           AND target.log_date = source.log_date
        WHEN MATCHED THEN UPDATE SET *
        WHEN NOT MATCHED THEN INSERT *
    """)

quarantine_df.createOrReplaceTempView("quarantine_staging")

if not spark.catalog.tableExists(QUARANTINE_TABLE):
    quarantine_df.write.format("delta").saveAsTable(QUARANTINE_TABLE)
else:
    spark.sql(f"""
        MERGE INTO {QUARANTINE_TABLE} AS target
        USING quarantine_staging AS source
        ON target._source_file = source._source_file
           AND target._file_modified_at = source._file_modified_at
        WHEN MATCHED THEN UPDATE SET *
        WHEN NOT MATCHED THEN INSERT *
    """)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 5: Verify Silver vs. Quarantine

# COMMAND ----------

display(spark.table(SILVER_TABLE))
display(spark.table(QUARANTINE_TABLE).select("_raw_log_date", "mood", "hours_worked", "daily_expense", "_dq_error_message", "_source_file"))
