# Databricks Lakehouse (`databricks/`)

PySpark notebooks and Delta Lake pipelines for MyDataHub running on **Databricks Free Edition**.

## Verified Workspace Capabilities (Free Edition)

Verified via [scripts/check_databricks_auth.py](../scripts/check_databricks_auth.py):

- **Unity Catalog:** Enabled (`workspace.mydatahub` schema + managed Volume `/Volumes/workspace/mydatahub/raw_landing`).
- **Compute:** Serverless compute for notebooks and `Serverless Starter Warehouse`.
- **Jobs API:** Accessible via `databricks-sdk` (supports programmatic job triggers from Airflow in Phase 6).
- **Authentication:** Personal Access Token (`DATABRICKS_HOST` + `DATABRICKS_TOKEN` in git-ignored `.env`).

## Notebooks

| Notebook | Layer | Description |
|---|---|---|
| [01_bronze_ingest.py](./notebooks/01_bronze_ingest.py) | Bronze | Reads multi-line JSON from Unity Catalog Volume, adds `_source_file`, `_file_modified_at`, `_ingested_at`, `_batch_id`, skips already-ingested file snapshots via `left_anti` join, and appends to `workspace.mydatahub.bronze_daily_logs` with `mergeSchema=true`. |
