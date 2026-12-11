"""Airflow DAG orchestrating MyDataHub end-to-end: ADLS -> Postgres & Databricks Medallion."""

from datetime import datetime, timedelta
import logging

from airflow import DAG
from airflow.operators.python import PythonOperator

from etl.orchestration.pipeline_tasks import (
    task_run_postgres_etl,
    task_sync_adls_to_databricks,
    task_trigger_databricks_job,
    task_upload_raw_to_adls,
)

logger = logging.getLogger(__name__)


def on_task_failure(context):
    """Log structured context when an Airflow task fails."""
    ti = context.get("task_instance")
    exc = context.get("exception")
    logger.error(
        "Airflow task failed | dag=%s | task=%s | run_id=%s | error=%s",
        ti.dag_id if ti else None,
        ti.task_id if ti else None,
        context.get("run_id"),
        exc,
    )


DEFAULT_ARGS = {
    "owner": "mydatahub",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "on_failure_callback": on_task_failure,
}

with DAG(
    dag_id="mydatahub_daily_pipeline",
    description="Daily MyDataHub pipeline: ADLS raw upload, Postgres OLTP load, and Databricks Bronze->Silver->Gold",
    default_args=DEFAULT_ARGS,
    start_date=datetime(2026, 12, 1),
    schedule="0 22 * * *",
    catchup=False,
    max_active_runs=1,
    tags=["mydatahub", "etl", "azure", "databricks"],
) as dag:
    # Upload raw files to ADLS BEFORE run_postgres_etl moves them out of raw/.
    upload_raw_to_adls = PythonOperator(
        task_id="upload_raw_to_adls",
        python_callable=task_upload_raw_to_adls,
    )

    run_postgres_etl = PythonOperator(
        task_id="run_postgres_etl",
        python_callable=task_run_postgres_etl,
    )

    sync_adls_to_databricks = PythonOperator(
        task_id="sync_adls_to_databricks_volume",
        python_callable=task_sync_adls_to_databricks,
    )

    trigger_databricks_medallion = PythonOperator(
        task_id="trigger_databricks_medallion_job",
        python_callable=task_trigger_databricks_job,
    )

    upload_raw_to_adls >> [run_postgres_etl, sync_adls_to_databricks]
    sync_adls_to_databricks >> trigger_databricks_medallion
