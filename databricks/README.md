# Databricks Lakehouse (`databricks/`)

PySpark notebooks and Delta Lake pipelines for MyDataHub running on **Databricks Free Edition**.

## Verified Workspace Capabilities (Free Edition)

Verified via [scripts/check_databricks_auth.py](../scripts/check_databricks_auth.py):

- **Unity Catalog:** Enabled (`workspace.mydatahub` schema + managed Volume `/Volumes/workspace/mydatahub/raw_landing`).
- **Compute:** Serverless compute for notebooks and `Serverless Starter Warehouse`.
- **Jobs API:** Accessible via `databricks-sdk` — multi-task Serverless job `mydatahub-medallion-pipeline` (`bronze_ingest` → `silver_transform` → `gold_analytics`) provisioned via [scripts/setup_databricks_job.py](../scripts/setup_databricks_job.py) and triggered via [etl/load/databricks_job_runner.py](../etl/load/databricks_job_runner.py).
- **Authentication:** Personal Access Token (`DATABRICKS_HOST` + `DATABRICKS_TOKEN` in git-ignored `.env`).

## Notebooks

| Notebook | Layer | Description |
|---|---|---|
| [01_bronze_ingest.py](./notebooks/01_bronze_ingest.py) | Bronze | Reads multi-line JSON from Unity Catalog Volume, adds `_source_file`, `_file_modified_at`, `_ingested_at`, `_batch_id`, skips already-ingested file snapshots via `left_anti` join, and appends to `workspace.mydatahub.bronze_daily_logs` with `mergeSchema=true`. |
| [02_silver_transform.py](./notebooks/02_silver_transform.py) | Silver + Quarantine | Flattens nested structs with ANSI-safe `try_to_date`/`try_cast`, deduplicates via `row_number()` window, evaluates 11 DQ rules into `_dq_errors`, and idempotently `MERGE`s valid rows into `silver_daily_logs` and invalid rows into `quarantine_daily_logs`. |
| [03_gold_analytics.py](./notebooks/03_gold_analytics.py) | Gold | Builds `gold_daily_metrics` (net cashflow, 7-day calendar rolling averages, cumulative expense), `gold_weekly_summary`, `gold_monthly_summary`, and `gold_habit_streaks` (calendar-consecutive `DENSE_RANK` + `DATE_SUB` streaks), plus Delta Time Travel verification. |
