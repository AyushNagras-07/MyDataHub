# MyDataHub — Project Status

**Last Updated:** 2026-12-11
**Current Branch:** `feature/airflow-orchestration`
**Current Phase:** Phase 6 — Apache Airflow Orchestration (Verified live end-to-end)

## Architecture Decisions
- **Cloud:** Microsoft Azure (Azure for Students, $100 credit) — ADLS Gen2 (`mydatahub.dfs.core.windows.net`) + Entra ID RBAC (`sp-mydatahub-etl`, `Storage Blob Data Contributor`) + Azure Cost Budgets.
- **Lakehouse:** Databricks Free Edition (no paid accounts) + Delta Lake Medallion (Bronze / Silver / Gold) + multi-task Serverless Job (`mydatahub-medallion-pipeline`).
- **Orchestration:** Apache Airflow 2.10.4 (`LocalExecutor`) in Docker Compose (`docker/docker-compose.airflow.yml`).
- **AI Analytics:** Free-tier LLM + read-only Gold-layer tool/SQL validation.

## Component Status
- **Batch ETL (`etl/`):** Hardened and merged to `main` (`a2ae3a2`, PR #7). ADLS Gen2 SHA-256 exporter (`adls_loader.py`), Volume bridge (`adls_databricks_bridge.py`), Databricks Job runner (`databricks_job_runner.py`), and Airflow task wrappers (`etl/orchestration/pipeline_tasks.py`).
- **PostgreSQL Schema & Views (`sql/`):** Implemented (10 tables, indexes, 3 summary views, monitoring queries). `001`/`002` query placeholders remain empty.
- **Docker (`docker/`):** `docker-compose.yml` updated (`5433:5432` host port); `docker-compose.airflow.yml` + `Dockerfile.airflow` running Airflow webserver (`:8080`), scheduler, metadata DB, and `mydatahub-airflow-oltp` (`:5433`).
- **Automated Tests (`tests/`):** 59 tests total (53 unit, 6 integration).
- **Databricks / Delta Lake (`databricks/`):** Bronze (`01_bronze_ingest.py`), Silver + Quarantine (`02_silver_transform.py`), Gold + Time Travel (`03_gold_analytics.py`), plus automated 3-task Job `mydatahub-medallion-pipeline` (`job_id=511042644734016`).
- **Azure (ADLS Gen2 / Entra ID / Budgets):** Live `mydatahub-lakehouse` container verified via Entra ID RBAC.
- **Airflow Orchestration (`airflow/`):** `mydatahub_daily_pipeline` verified live end-to-end across 2 consecutive runs (`scheduled__2026-12-09T22:00:00+00:00` and `manual__2026-12-11T11:38:58+00:00`), processing 5 JSONs to Postgres + ADLS + Databricks cleanly with idempotent rerun verified.
- **AI Analytics / FastAPI / React:** Not started (Phase 7 next).

## Active Risks & Blockers
1. Keep Docker Postgres mapped to host port `5433` when host PostgreSQL occupies `5432`.

## Next Milestone
- Review and merge `feature/airflow-orchestration` PR into `main`.
- Move to Phase 7: Grounded, read-only AI-powered analytics over curated Gold datasets.
