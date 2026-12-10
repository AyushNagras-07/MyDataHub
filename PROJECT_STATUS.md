# MyDataHub — Project Status

**Last Updated:** 2026-12-10
**Current Branch:** `feature/azure-adls-ingestion`
**Current Phase:** Phase 5 — Azure Cloud Implementation (ADLS Gen2 + Entra ID + Databricks Bridge)

## Architecture Decisions
- **Cloud:** Microsoft Azure (Azure for Students, $100 credit) — ADLS Gen2 (`mydatahub.dfs.core.windows.net`) + Entra ID RBAC (`sp-mydatahub-etl`, `Storage Blob Data Contributor`) + Azure Cost Budgets.
- **Lakehouse:** Databricks Free Edition (no paid accounts) + Delta Lake Medallion (Bronze / Silver / Gold).
- **Orchestration:** Apache Airflow (Docker Compose, local).
- **AI Analytics:** Free-tier LLM + read-only Gold-layer tool/SQL validation.

## Component Status
- **Batch ETL (`etl/`):** Hardened and merged to `main` (`a2ae3a2`, PR #7). Added idempotent ADLS Gen2 SHA-256 exporter (`etl/load/adls_loader.py`) and ADLS → Databricks Volume sync bridge (`etl/load/adls_databricks_bridge.py`).
- **PostgreSQL Schema & Views (`sql/`):** Implemented (10 tables, indexes, 3 summary views, monitoring queries). `001`/`002` query placeholders remain empty.
- **Docker (`docker/`):** Implemented (`postgres:16` + `etl` service). Daemon currently stopped.
- **Automated Tests (`tests/`):** 52 tests total (46 unit passing, 6 integration pending Docker Postgres startup).
- **Databricks / Delta Lake (`databricks/`):** Phases 3 & 4 merged to `main` (`c317621`, PR #9): Bronze (`01_bronze_ingest.py`), Silver + Quarantine (`02_silver_transform.py`), Gold + Time Travel (`03_gold_analytics.py`).
- **Azure (ADLS Gen2 / Entra ID / Budgets):** Phase 5 completed and verified against live `mydatahub-lakehouse` container (`raw`, `bronze`, `silver`, `gold`, `quarantine`, `logs`) via Entra ID RBAC (`scripts/check_azure_adls.py`). Uploaded `etl/data/raw/*.json` idempotently and verified sync bridge to Databricks Volume.
- **Airflow Orchestration:** Not started (Phase 6 next).
- **AI Analytics / FastAPI / React:** Not started (`backend/`, `frontend/` empty scaffolding).

## Active Risks & Blockers
1. Docker daemon is stopped, so the 6 PostgreSQL integration tests have not been executed yet since Phase 2.

## Next Milestone
- Review and merge `feature/azure-adls-ingestion` PR into `main`.
- Move to Phase 6: Apache Airflow orchestration in Docker Compose (automating ADLS upload → Databricks Volume sync → Databricks Jobs API pipeline run).
