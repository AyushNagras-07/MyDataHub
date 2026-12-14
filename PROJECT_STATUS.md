# MyDataHub — Project Status

**Last Updated:** 2026-12-14
**Current Branch:** `feature/ai-gold-analytics`
**Current Phase:** Phase 7 — Grounded AI-Powered Gold Analytics

## Architecture Decisions
- **Cloud:** Microsoft Azure (Azure for Students, $100 credit) — ADLS Gen2 (`mydatahub.dfs.core.windows.net`) + Entra ID RBAC (`sp-mydatahub-etl`, `Storage Blob Data Contributor`) + Azure Cost Budgets.
- **Lakehouse:** Databricks Free Edition (no paid accounts) + Delta Lake Medallion (Bronze / Silver / Gold) + multi-task Serverless Job (`mydatahub-medallion-pipeline`) + `Serverless Starter Warehouse`.
- **Orchestration:** Apache Airflow 2.10.4 (`LocalExecutor`) in Docker Compose (`docker/docker-compose.airflow.yml`).
- **AI Analytics:** Read-only, validated access to curated Gold tables (`ai/`) powered by Google Gemini Free Tier (or Groq) with deterministic fallback. *(Removed unused web `backend/` and `frontend/` scaffolding to stay focused on Data Engineering + AI Analytics.)*

## Component Status
- **Batch ETL (`etl/`):** Hardened and merged (`a2ae3a2`, PR #7). ADLS Gen2 SHA-256 exporter (`adls_loader.py`), Volume bridge (`adls_databricks_bridge.py`), Databricks Job runner (`databricks_job_runner.py`), and Airflow task wrappers (`etl/orchestration/pipeline_tasks.py`).
- **PostgreSQL Schema & Views (`sql/`):** Implemented (10 tables, indexes, 3 summary views, monitoring queries). `001`/`002` query placeholders remain empty.
- **Docker (`docker/`):** `docker-compose.yml` (`5433:5432`) and `docker-compose.airflow.yml` + `Dockerfile.airflow`.
- **Automated Tests (`tests/`):** 89 tests total (83 unit, 6 integration).
- **Databricks / Delta Lake (`databricks/`):** Bronze (`01_bronze_ingest.py`), Silver + Quarantine (`02_silver_transform.py`), Gold + Time Travel (`03_gold_analytics.py`), plus multi-task Job `mydatahub-medallion-pipeline` (`job_id=511042644734016`).
- **Azure (ADLS Gen2 / Entra ID / Budgets):** Live `mydatahub-lakehouse` container verified via Entra ID RBAC.
- **Airflow Orchestration (`airflow/`):** `mydatahub_daily_pipeline` verified live end-to-end and merged to `main` (`f99f15f`, PR #11).
- **AI Analytics (`ai/`):** Implemented (`sql_guard.py`, `gold_client.py`, `tools.py`, `llm_client.py`, `analytics_service.py`, `ask.py`) + 30 unit tests. Ready for live Databricks Gold + Gemini Free Tier verification.

## Active Risks & Blockers
1. `GEMINI_API_KEY` must be set in `.env` for live Gemini synthesis (without it, deterministic Gold summary fallback operates safely).

## Next Milestone
- Verify live `python -m ai.ask "..."` against Databricks Gold tables (with `GEMINI_API_KEY` if set, or deterministic fallback).
- Open and merge `feature/ai-gold-analytics` PR, then finish Phase 8 (final portfolio polish, `.env.example`, recovery runbook, resume bullets).
