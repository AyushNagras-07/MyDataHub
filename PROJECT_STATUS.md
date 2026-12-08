# MyDataHub — Project Status

**Last Updated:** 2026-12-08
**Current Branch:** `feature/databricks-foundations`
**Current Phase:** Phase 3 — Databricks Foundations (PR ready for review)

## Architecture Decisions
- **Cloud:** Microsoft Azure (Azure for Students, $100 credit) — ADLS Gen2 + Entra ID RBAC + Azure Budgets.
- **Lakehouse:** Databricks Free Edition (no paid accounts) + Delta Lake Medallion (Bronze / Silver / Gold).
- **Orchestration:** Apache Airflow (Docker Compose, local).
- **AI Analytics:** Free-tier LLM + read-only Gold-layer tool/SQL validation.

## Component Status
- **Batch ETL (`etl/`):** Hardened and merged to `main` (`a2ae3a2`, PR #7).
- **PostgreSQL Schema & Views (`sql/`):** Implemented (10 tables, indexes, 3 summary views, monitoring queries). `001`/`002` query placeholders remain empty.
- **Docker (`docker/`):** Implemented (`postgres:16` + `etl` service). Daemon currently stopped.
- **Automated Tests (`tests/`):** 45 tests total (39 unit passing, 6 integration pending Docker Postgres startup).
- **Databricks / Delta Lake (`databricks/`):** Phase 3 completed on `feature/databricks-foundations`. Free Edition PAT auth (`scripts/check_databricks_auth.py`), Unity Catalog (`workspace.mydatahub`), Volume `raw_landing`, Jobs API, and Serverless Starter Warehouse verified. `01_bronze_ingest.py` executed and verified across initial load, idempotent rerun (`left_anti`), and raw invalid-record ingestion.
- **Azure (ADLS Gen2 / Entra ID / Budgets):** Not started (`az` CLI not yet installed).
- **Airflow Orchestration:** Not started.
- **AI Analytics / FastAPI / React:** Not started (`backend/`, `frontend/` empty scaffolding).

## Active Risks & Blockers
1. Docker daemon is stopped, so the 6 PostgreSQL integration tests have not been executed yet since Phase 2.
2. Azure ADLS Gen2 direct connectivity from Databricks Free Edition will be tested in Phase 5 (fallback bridge via Unity Catalog Volumes / Jobs API is already confirmed viable).

## Next Milestone
- Review and merge `feature/databricks-foundations` PR into `main`.
- Move to Phase 4: Silver layer (DQ validation, Quarantine, Window deduplication, `MERGE INTO`) and Gold analytical Delta tables.
