# MyDataHub

A production-style personal Data Engineering platform that collects, validates, transforms, orchestrates, and analyzes everyday personal metrics (mood, work, learning, finance, food, and habits) across an operational **PostgreSQL OLTP** store, **Azure Data Lake Storage Gen2**, a **Databricks Delta Lake Medallion Lakehouse**, **Apache Airflow**, and a **grounded read-only AI analytics layer**.

---

## End-to-End Architecture

```mermaid
flowchart LR
    R["Raw Daily JSON<br/>etl/data/raw/*.json"] -->|1. SHA-256 idempotent upload| ADLS["Azure ADLS Gen2<br/>mydatahub-lakehouse/raw/<br/>(Entra ID RBAC)"]
    R -->|2. Batch ETL + retry| PG[("PostgreSQL OLTP<br/>10 tables + audit")]
    PG -->|views| V["daily / weekly /<br/>monthly_summary"]

    ADLS -->|3. SDK Volume sync| VOL["Databricks Volume<br/>raw_landing/"]
    VOL --> B["Bronze Delta<br/>01_bronze_ingest"]
    B --> S["Silver Delta + MERGE INTO<br/>02_silver_transform"]
    B -->|DQ failures| Q["Quarantine Delta<br/>quarantine_daily_logs"]
    S --> G["Gold Delta Tables<br/>daily / weekly / monthly / streaks"]

    AF["Apache Airflow<br/>(Docker LocalExecutor)"] -. orchestrates .-> ADLS
    AF -. orchestrates .-> PG
    AF -. orchestrates .-> VOL
    AF -. Jobs API .-> B

    U["Natural-Language Question<br/>python -m ai.ask"] --> GUARD["SQL Guard + Tools<br/>(Gold allowlist, SELECT-only)"]
    GUARD --> WH["Databricks Serverless<br/>SQL Warehouse"]
    WH --> G
    WH --> AI["Gemini Free Tier<br/>(Grounded + Cited)"]
```

---

## Core Engineering Highlights

- **Operational OLTP & Auditability (`etl/`, `sql/`):** Vertical-partitioned PostgreSQL schema (`daily_logs` hub + 6 topic tables), single-transaction upserts (`ON CONFLICT`), exponential-backoff retries restricted to transient DB errors, independent `pipeline_runs` / `pipeline_errors` audit transactions, and filename collision protection.
- **Azure Cloud Storage (`etl/load/adls_loader.py`):** ADLS Gen2 with Hierarchical Namespace (`mydatahub.dfs.core.windows.net`), least-privilege Microsoft Entra ID Service Principal (`Storage Blob Data Contributor`), and SHA-256 metadata checks to skip unchanged files.
- **Databricks Medallion Lakehouse (`databricks/`):**
  - **Bronze (`01_bronze_ingest.py`):** Multi-line JSON ingestion from Unity Catalog Volume with `_metadata` lineage, `left_anti` file-snapshot idempotency, and `mergeSchema=true`.
  - **Silver + Quarantine (`02_silver_transform.py`):** ANSI-safe `try_cast` / `try_to_date`, `row_number()` window deduplication, 11 DQ checks into `_dq_errors`, Quarantine routing, and atomic `MERGE INTO`.
  - **Gold (`03_gold_analytics.py`):** Calendar-based 7-day rolling windows (`UNIX_DATE`), cumulative cashflow, weekly/monthly rollups, gaps-and-islands habit streaks (`DENSE_RANK` + `DATE_SUB`), and Delta Time Travel (`VERSION AS OF`).
- **Orchestration (`airflow/`, `docker/`):** Dockerized Apache Airflow (`LocalExecutor` + metadata DB + OLTP Postgres) orchestrating ADLS upload → parallel Postgres ETL & Databricks Volume sync → 3-task Serverless Databricks Job via `databricks-sdk`.
- **Grounded AI Analytics (`ai/`):** Two-step planner + synthesis powered by Google Gemini Free Tier (`gemini-3.5-flash-lite`) over live Databricks Gold Delta tables, protected by a strict read-only SQL guard (Gold allowlist, `SELECT`-only, PII blocking, `LIMIT <= 100`), retry on `429`/`5xx`, deterministic fallback, and query/row citations.

---

## Project Structure

```text
MyDataHub/
├── etl/
│   ├── config/            # settings.py (paths, USER_ID, retry config), logging_config.py
│   ├── data/              # raw/, processed/, failed/ JSON lifecycle folders
│   ├── extract/           # daily_input.py (UTF-8 JSON parsing)
│   ├── validation/        # daily_validation.py (date, range, type, boolean checks)
│   ├── transform/         # daily_transform.py (section normalization)
│   ├── load/              # postgres_loader.py, pipeline_run_loader.py, adls_loader.py,
│   │                      # adls_databricks_bridge.py, databricks_job_runner.py
│   ├── orchestration/     # pipeline_tasks.py (Airflow-callable task wrappers)
│   ├── utils/             # retry.py (exponential backoff), file_handler.py
│   └── pipeline.py        # Batch ETL orchestrator
├── sql/
│   ├── schema/            # 001–010 DDL scripts (personal domain + pipeline audit domain)
│   ├── indexes/           # 001_indexes.sql
│   ├── views/             # daily_summary, weekly_summary, monthly_summary
│   ├── queries/           # Analytics & pipeline monitoring SQL
│   └── seeds/             # Initial user seed
├── databricks/
│   └── notebooks/         # 01_bronze_ingest.py, 02_silver_transform.py, 03_gold_analytics.py
├── airflow/
│   └── dags/              # mydatahub_daily_pipeline.py
├── ai/
│   ├── sql_guard.py       # Read-only Gold SQL allowlist & injection validator
│   ├── gold_client.py     # Databricks Serverless SQL Warehouse client
│   ├── tools.py           # Curated Gold analytical queries & schema reference
│   ├── llm_client.py      # Gemini / Groq REST client with 429/5xx retries
│   ├── analytics_service.py # Grounded planner + synthesis + traceability
│   └── ask.py             # CLI entry point
├── docker/
│   ├── Dockerfile & docker-compose.yml            # Standalone Postgres + ETL container
│   ├── Dockerfile.airflow & docker-compose.airflow.yml # LocalExecutor Airflow stack
│   └── init/              # Container DB initialization scripts (synced with sql/)
├── scripts/               # check_databricks_auth.py, check_azure_adls.py, setup_databricks_job.py
├── docs/                  # RECOVERY_RUNBOOK.md
├── tests/                 # Unit tests + live PostgreSQL integration tests
├── .env.example           # Secret-free environment template
└── requirements.txt
```

---

## Database Schema (PostgreSQL OLTP)

```mermaid
erDiagram
    USERS ||--o{ DAILY_LOGS : "has"
    DAILY_LOGS ||--o| PERSONAL_LOGS : "has"
    DAILY_LOGS ||--o| OFFICE_LOGS : "has"
    DAILY_LOGS ||--o| LEARNING_LOGS : "has"
    DAILY_LOGS ||--o| FINANCE_LOGS : "has"
    DAILY_LOGS ||--o| FOOD_LOGS : "has"
    DAILY_LOGS ||--o| HABIT_LOGS : "has"
    PIPELINE_RUNS ||--o{ PIPELINE_ERRORS : "has"
```

`daily_logs` enforces `UNIQUE(user_id, log_date)` and links 1:0..1 (`UNIQUE(daily_log_id)`, `ON DELETE CASCADE`) to six topic tables, while `pipeline_runs` and `pipeline_errors` commit on independent transactions so audit trails survive data-load rollbacks. Full details in [sql/schema/README.md](./sql/schema/README.md).

---

## Setup & Usage

### 1. Local Environment
```bash
git clone git@github.com:AyushNagras-07/MyDataHub.git
cd MyDataHub

python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env       # fill in Postgres, Azure, Databricks, and Gemini credentials
```

### 2. Run Local Batch ETL
```bash
# Drop daily JSON files into etl/data/raw/, then run:
python -m etl.pipeline
```

### 3. Run Cloud Sync & Databricks Job Manually
```bash
python scripts/check_azure_adls.py          # verify Entra ID RBAC
python scripts/check_databricks_auth.py     # verify Databricks PAT + Unity Catalog
python -m etl.load.adls_loader              # idempotent SHA-256 upload to ADLS Gen2
python -m etl.load.adls_databricks_bridge   # sync ADLS -> Databricks Volume
python scripts/setup_databricks_job.py      # provision/update 3-task Serverless Job
python -m etl.load.databricks_job_runner    # trigger Bronze -> Silver -> Gold job
```

### 4. Run Full Orchestration with Docker Airflow
```bash
docker compose --env-file docker/.env -f docker/docker-compose.airflow.yml up -d
# Airflow UI: http://localhost:8080 (default admin / admin)

# Stop containers when done:
docker compose --env-file docker/.env -f docker/docker-compose.airflow.yml down
```

### 5. Query Gold Metrics with Grounded AI
```bash
python -m ai.ask "How did my mood and study hours trend weekly?"
python -m ai.ask "Compare my average mood on exercise days versus non-exercise days"
```

---

## Testing

```bash
# Fast unit tests only (no DB or cloud calls required)
pytest tests/ --ignore=tests/integration -v

# Live PostgreSQL integration tests (requires .env.test + schema applied)
python -m pytest tests/integration -v

# Full suite
python -m pytest -v
```

See [tests/README.md](./tests/README.md) for the complete breakdown of unit and integration tests.

---

## Implementation Status

| Component | Status |
|---|---|
| Local ETL pipeline (`extract` → `validate` → `transform` → `load`) | ✅ Implemented |
| PostgreSQL OLTP schema, indexes, views, monitoring SQL | ✅ Implemented |
| Docker Compose (`postgres:16`, `etl`, Airflow `LocalExecutor`) | ✅ Implemented |
| Azure ADLS Gen2 + Entra ID RBAC ingestion & Volume sync | ✅ Implemented |
| Databricks Free Edition Medallion (`Bronze` / `Silver` + `Quarantine` / `Gold`) | ✅ Implemented |
| Databricks Jobs API 3-task Serverless job + Airflow DAG | ✅ Implemented |
| Grounded Gemini AI Gold analytics + read-only SQL guard | ✅ Implemented |
| Automated unit + integration test suite | ✅ Implemented |
| `.env.example` & Operations Recovery Runbook | ✅ Implemented |
| `001_validation_queries.sql`, `002_constraint_tests.sql` | ⏳ Empty placeholder files |

---

## Documentation Index

- [Operations & Failure Recovery Runbook](./docs/RECOVERY_RUNBOOK.md)
- [ETL Documentation](./etl/README.md) ([Extract](./etl/extract/README.md), [Validation](./etl/validation/README.md), [Transform](./etl/transform/README.md), [Load](./etl/load/README.md), [Utils](./etl/utils/README.md))
- [Database Documentation](./sql/README.md) ([Schema](./sql/schema/README.md), [Queries](./sql/queries/README.md))
- [Databricks Lakehouse](./databricks/README.md)
- [Grounded AI Gold Analytics](./ai/README.md)
- [Testing Documentation](./tests/README.md)

**Author:** Ayush Nagras — [github.com/AyushNagras-07](https://github.com/AyushNagras-07)
