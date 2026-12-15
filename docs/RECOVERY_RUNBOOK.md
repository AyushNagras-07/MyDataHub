# MyDataHub — Operations & Failure Recovery Runbook

Practical recovery procedures for every layer of MyDataHub, designed around idempotency so reruns never duplicate data.

---

## 1. Local Batch ETL Failure Recovery (`etl/`)

### Inspect What Failed
Query the audit tables using [sql/queries/004_pipeline_monitoring.sql](../sql/queries/004_pipeline_monitoring.sql) or directly in PostgreSQL:
```sql
SELECT r.id, r.started_at, r.status, e.file_name, e.stage, e.error_type, e.error_message
FROM pipeline_runs r
LEFT JOIN pipeline_errors e ON r.id = e.pipeline_run_id
ORDER BY r.started_at DESC
LIMIT 20;
```

### Recover a Failed File
1. Open the quarantined file in `etl/data/failed/<filename>.json` and fix the JSON syntax or out-of-range value reported in `pipeline_errors.error_message`.
2. Move the corrected file back into `etl/data/raw/`.
3. Re-run `python -m etl.pipeline`.
   - `postgres_loader.py` upserts safely on `(user_id, log_date)` and `daily_log_id`.
   - If the filename already exists in `etl/data/processed/`, `_archive_file()` automatically calls `move_file_unique()` with a UTC timestamp suffix instead of failing the batch.

---

## 2. Azure ADLS Gen2 & Databricks Volume Sync Recovery

- Re-running `python -m etl.load.adls_loader` compares local SHA-256 hashes against ADLS `sha256` metadata:
  - Unchanged files are skipped (`0` redundant writes).
  - Corrected files with a changed hash overwrite safely.
- Re-running `python -m etl.load.adls_databricks_bridge` syncs any files missing from `/Volumes/workspace/mydatahub/raw_landing/` (pass `overwrite=True` if replacing an edited file with the same name).
- Run `python scripts/check_azure_adls.py` and `python scripts/check_databricks_auth.py` to verify Entra ID RBAC and Databricks PAT health after secret/token rotation.

---

## 3. Databricks Quarantine & Delta Time Travel Recovery

### Recovering a Quarantined Record (`quarantine_daily_logs`)
1. Inspect failed rows and reasons:
   ```sql
   SELECT _raw_log_date, _dq_error_message, _source_file, _quarantined_at
   FROM workspace.mydatahub.quarantine_daily_logs
   ORDER BY _quarantined_at DESC;
   ```
2. Upload the corrected JSON to `/Volumes/workspace/mydatahub/raw_landing/` (updating `_file_modified_at`).
3. Re-run the Medallion Job (`python -m etl.load.databricks_job_runner`):
   - `01_bronze_ingest` detects the new `_file_modified_at` and appends the corrected raw snapshot.
   - `02_silver_transform` deduplicates via `row_number()` (newest timestamp wins) and merges the valid row into `silver_daily_logs`.

### Rolling Back Gold Tables via Delta Lake Time Travel
If a buggy transformation reaches Gold:
```sql
-- 1. Inspect Delta transaction history
DESCRIBE HISTORY workspace.mydatahub.gold_daily_metrics;

-- 2. Preview an earlier trusted version
SELECT * FROM workspace.mydatahub.gold_daily_metrics VERSION AS OF 0;

-- 3. Restore atomically to the last known good version
RESTORE TABLE workspace.mydatahub.gold_daily_metrics TO VERSION AS OF 0;
```

---

## 4. Airflow Orchestration Recovery (Docker Compose)

- **UI:** `http://localhost:8080`
- **Clear & retry a failed downstream task:** Because `upload_raw_to_adls`, `run_postgres_etl`, `sync_adls_to_databricks_volume`, and `trigger_databricks_medallion_job` are idempotent, clearing a failed task or re-triggering `mydatahub_daily_pipeline` recovers cleanly with zero duplicate rows.
- **Stop containers when idle:**
  ```bash
  docker compose --env-file docker/.env -f docker/docker-compose.airflow.yml down
  ```
