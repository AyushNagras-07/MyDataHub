# Databricks notebook source
# MAGIC %md
# MAGIC # 03 — Gold Analytics & Delta Time Travel
# MAGIC
# MAGIC **Source:** `workspace.mydatahub.silver_daily_logs`
# MAGIC **Targets:**
# MAGIC - `workspace.mydatahub.gold_daily_metrics` (net cashflow, 7-day rolling averages, cumulative expense)
# MAGIC - `workspace.mydatahub.gold_weekly_summary` (weekly aggregations)
# MAGIC - `workspace.mydatahub.gold_monthly_summary` (monthly aggregations)
# MAGIC - `workspace.mydatahub.gold_habit_streaks` (calendar-consecutive exercise streaks via `DENSE_RANK` + `DATE_SUB`)

# COMMAND ----------

CATALOG = "workspace"
SCHEMA = "mydatahub"
SILVER_TABLE = f"{CATALOG}.{SCHEMA}.silver_daily_logs"
GOLD_DAILY_TABLE = f"{CATALOG}.{SCHEMA}.gold_daily_metrics"
GOLD_WEEKLY_TABLE = f"{CATALOG}.{SCHEMA}.gold_weekly_summary"
GOLD_MONTHLY_TABLE = f"{CATALOG}.{SCHEMA}.gold_monthly_summary"
GOLD_STREAKS_TABLE = f"{CATALOG}.{SCHEMA}.gold_habit_streaks"

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1: Build `gold_daily_metrics` (Rolling 7-Day Window + Cumulative Expense)
# MAGIC
# MAGIC Note: Using `ORDER BY UNIX_DATE(log_date) RANGE BETWEEN 6 PRECEDING AND CURRENT ROW`
# MAGIC gives a true 7-calendar-day rolling window in Spark SQL even if some dates were not logged.

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE TABLE {GOLD_DAILY_TABLE} AS
SELECT
    user_id,
    log_date,
    mood,
    hours_worked,
    study_hours,
    daily_expense,
    income_received,
    COALESCE(income_received, 0) - COALESCE(daily_expense, 0) AS net_cashflow,
    ROUND(
        AVG(mood) OVER (
            PARTITION BY user_id
            ORDER BY UNIX_DATE(log_date)
            RANGE BETWEEN 6 PRECEDING AND CURRENT ROW
        ),
        2
    ) AS rolling_7d_avg_mood,
    ROUND(
        AVG(study_hours) OVER (
            PARTITION BY user_id
            ORDER BY UNIX_DATE(log_date)
            RANGE BETWEEN 6 PRECEDING AND CURRENT ROW
        ),
        2
    ) AS rolling_7d_avg_study_hours,
    ROUND(
        SUM(COALESCE(daily_expense, 0)) OVER (
            PARTITION BY user_id
            ORDER BY log_date
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ),
        2
    ) AS cumulative_expense,
    exercise_done,
    pushups,
    reading_pages,
    current_timestamp() AS _gold_updated_at
FROM {SILVER_TABLE}
""")

display(spark.table(GOLD_DAILY_TABLE))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2: Build `gold_weekly_summary` & `gold_monthly_summary`

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE TABLE {GOLD_WEEKLY_TABLE} AS
SELECT
    user_id,
    DATE_TRUNC('WEEK', log_date)::DATE AS week_start,
    COUNT(*) AS days_logged,
    ROUND(COALESCE(SUM(hours_worked), 0), 2) AS total_office_hours,
    ROUND(AVG(hours_worked), 2) AS avg_office_hours,
    ROUND(COALESCE(SUM(study_hours), 0), 2) AS total_study_hours,
    ROUND(AVG(study_hours), 2) AS avg_study_hours,
    ROUND(AVG(mood), 2) AS avg_mood,
    ROUND(COALESCE(SUM(daily_expense), 0), 2) AS total_expense,
    ROUND(COALESCE(SUM(income_received), 0), 2) AS total_income,
    COALESCE(SUM(tea_coffee_count), 0) AS total_tea_coffee,
    ROUND(AVG(tea_coffee_count), 2) AS avg_tea_coffee,
    COALESCE(SUM(pushups), 0) AS total_pushups,
    SUM(CASE WHEN exercise_done THEN 1 ELSE 0 END) AS exercise_days,
    SUM(CASE WHEN bath_taken THEN 1 ELSE 0 END) AS bath_days,
    COALESCE(SUM(reading_pages), 0) AS total_reading_pages,
    current_timestamp() AS _gold_updated_at
FROM {SILVER_TABLE}
GROUP BY user_id, DATE_TRUNC('WEEK', log_date)::DATE
""")

spark.sql(f"""
CREATE OR REPLACE TABLE {GOLD_MONTHLY_TABLE} AS
SELECT
    user_id,
    DATE_TRUNC('MONTH', log_date)::DATE AS month_start,
    COUNT(*) AS days_logged,
    ROUND(COALESCE(SUM(hours_worked), 0), 2) AS total_office_hours,
    ROUND(AVG(hours_worked), 2) AS avg_office_hours,
    ROUND(COALESCE(SUM(study_hours), 0), 2) AS total_study_hours,
    ROUND(AVG(study_hours), 2) AS avg_study_hours,
    ROUND(AVG(mood), 2) AS avg_mood,
    ROUND(COALESCE(SUM(daily_expense), 0), 2) AS total_expense,
    ROUND(COALESCE(SUM(income_received), 0), 2) AS total_income,
    COALESCE(SUM(tea_coffee_count), 0) AS total_tea_coffee,
    ROUND(AVG(tea_coffee_count), 2) AS avg_tea_coffee,
    COALESCE(SUM(pushups), 0) AS total_pushups,
    SUM(CASE WHEN exercise_done THEN 1 ELSE 0 END) AS exercise_days,
    SUM(CASE WHEN bath_taken THEN 1 ELSE 0 END) AS bath_days,
    COALESCE(SUM(reading_pages), 0) AS total_reading_pages,
    current_timestamp() AS _gold_updated_at
FROM {SILVER_TABLE}
GROUP BY user_id, DATE_TRUNC('MONTH', log_date)::DATE
""")

display(spark.table(GOLD_WEEKLY_TABLE))
display(spark.table(GOLD_MONTHLY_TABLE))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3: Build `gold_habit_streaks` (Calendar-Consecutive Gaps-and-Islands)
# MAGIC
# MAGIC Filters to `exercise_done = TRUE`, assigns `DENSE_RANK()` ordered by `log_date`,
# MAGIC and subtracts that rank from `log_date` with `DATE_SUB(...)`. Consecutive calendar days
# MAGIC map to the exact same `streak_group_date`.

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE TABLE {GOLD_STREAKS_TABLE} AS
WITH active_days AS (
    SELECT
        user_id,
        log_date,
        DATE_SUB(
            log_date,
            CAST(DENSE_RANK() OVER (PARTITION BY user_id ORDER BY log_date) AS INT)
        ) AS streak_group_date
    FROM {SILVER_TABLE}
    WHERE exercise_done = TRUE
),
streak_summary AS (
    SELECT
        user_id,
        MIN(log_date) AS streak_start,
        MAX(log_date) AS streak_end,
        COUNT(DISTINCT log_date) AS streak_length
    FROM active_days
    GROUP BY user_id, streak_group_date
)
SELECT
    user_id,
    streak_start,
    streak_end,
    streak_length,
    MAX(streak_length) OVER (PARTITION BY user_id) AS longest_streak,
    current_timestamp() AS _gold_updated_at
FROM streak_summary
""")

display(spark.table(GOLD_STREAKS_TABLE))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4: Delta Lake Time Travel & Audit History
# MAGIC
# MAGIC Every `CREATE OR REPLACE` / `MERGE` writes a new Delta transaction log version.
# MAGIC You can inspect earlier versions with `VERSION AS OF 0` or recover via `RESTORE TABLE ... TO VERSION AS OF 0`.

# COMMAND ----------

# MAGIC %sql
# MAGIC DESCRIBE HISTORY workspace.mydatahub.gold_daily_metrics;

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT user_id, log_date, net_cashflow, rolling_7d_avg_mood, cumulative_expense
# MAGIC FROM workspace.mydatahub.gold_daily_metrics VERSION AS OF 0;
