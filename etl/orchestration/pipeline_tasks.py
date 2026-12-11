"""Composable task functions invoked by the Airflow DAG and CLI smoke tests."""

import logging

from etl.load.adls_databricks_bridge import sync_adls_to_databricks_volume
from etl.load.adls_loader import upload_raw_json_files
from etl.load.databricks_job_runner import trigger_databricks_job
from etl.pipeline import run_pipeline

logger = logging.getLogger(__name__)


def task_upload_raw_to_adls(**_context) -> dict:
    """Idempotently upload local raw JSON files to Azure ADLS Gen2."""
    summary = upload_raw_json_files()
    logger.info("ADLS upload task complete | %s", summary)
    return summary


def task_run_postgres_etl(**_context) -> None:
    """Run local batch ETL from raw JSON into PostgreSQL OLTP."""
    run_pipeline()
    logger.info("PostgreSQL ETL task complete")


def task_sync_adls_to_databricks(**_context) -> dict:
    """Sync new JSON files from ADLS Gen2 into Databricks Unity Catalog Volume."""
    summary = sync_adls_to_databricks_volume()
    logger.info("ADLS -> Databricks Volume sync complete | %s", summary)
    return summary


def task_trigger_databricks_job(**_context) -> dict:
    """Trigger and wait for the Databricks Medallion multi-task job."""
    summary = trigger_databricks_job()
    logger.info("Databricks Medallion job complete | %s", summary)
    return summary
