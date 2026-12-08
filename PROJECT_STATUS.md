# MyDataHub — Project Status

**Last Updated:** 2026-12-08
**Current Branch:** `feature/pipeline-hardening`
**Current Phase:** Phase 2 — Finish ETL Hardening (PR ready for review)

## Architecture Decisions
- **Cloud:** Microsoft Azure (Azure for Students, $100 credit) — ADLS Gen2 + Entra ID RBAC + Azure Budgets.
- **Lakehouse:** Databricks Free Edition (no paid accounts) + Delta Lake Medallion (Bronze / Silver / Gold).
- **Orchestration:** Apache Airflow (Docker Compose, local).
- **AI Analytics:** Free-tier LLM + read-only Gold-layer tool/SQL validation.

## Component Status
- **Batch ETL (`etl/`):** Phase 2 hardening completed (boolean/null/time/int validation, null-section transform normalization, partial-update safe upserts, file collision fallback, audit DB error fallback).
- **PostgreSQL Schema & Views (`sql/`):** Implemented (10 tables, indexes, 3 summary views, monitoring queries). Fixed incomplete combined query in `sql/queries/003_analytics_queries.sql`. `001`/`002` query files remain empty placeholders.
- **Docker (`docker/`):** Implemented (`postgres:16` + `etl` service); healthcheck parameterized with `$$POSTGRES_USER` and `$$POSTGRES_DB`. Daemon currently stopped.
- **Automated Tests (`tests/`):** 45 tests total (39 unit, 6 integration). **39/39 unit tests passing** (`venv/bin/pytest tests/ --ignore=tests/integration -v`). The 6 integration tests require Docker Postgres running.
- **Databricks / Delta Lake:** Not started (Free Edition account exists; capabilities to be inspected in Phase 3).
- **Azure (ADLS Gen2 / Entra ID / Budgets):** Not started (`az` CLI not yet installed).
- **Airflow Orchestration:** Not started.
- **AI Analytics / FastAPI / React:** Not started (`backend/`, `frontend/` empty scaffolding).

## Active Risks & Blockers
1. Docker daemon is stopped, so the 6 PostgreSQL integration tests have not been executed yet after Phase 2 edits.
2. Databricks Free Edition external Azure Storage connectivity must be verified in Phase 3 before finalizing ADLS Gen2 ↔ Databricks integration.

## Next Milestone
- Review and merge the `feature/pipeline-hardening` PR into `main` (and run the 6 integration tests once Docker is started).
- Move to Phase 3: inspect Databricks Free Edition workspace capabilities.
