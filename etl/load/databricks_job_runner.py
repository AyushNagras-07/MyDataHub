"""Trigger and monitor Databricks Jobs via databricks-sdk."""

from datetime import timedelta
import logging
import os
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.jobs import RunResultState

from etl.load.adls_databricks_bridge import get_databricks_client

logger = logging.getLogger(__name__)

DEFAULT_JOB_NAME = "mydatahub-medallion-pipeline"


def find_job_id_by_name(
    workspace_client: WorkspaceClient,
    job_name: str = DEFAULT_JOB_NAME,
) -> int:
    """Resolve a Databricks job_id by exact job name."""
    for job in workspace_client.jobs.list(name=job_name):
        if job.settings and job.settings.name == job_name and job.job_id is not None:
            return job.job_id
    raise LookupError(f"Databricks job not found: {job_name}")


def trigger_databricks_job(
    job_id: int | None = None,
    job_name: str = DEFAULT_JOB_NAME,
    timeout_minutes: int = 15,
    workspace_client: WorkspaceClient | None = None,
) -> dict:
    """Trigger a Databricks job and wait for completion, returning run metadata."""
    client = workspace_client or get_databricks_client()

    env_job_id = os.getenv("DATABRICKS_JOB_ID", "").strip()
    if job_id is not None:
        resolved_job_id = int(job_id)
    elif env_job_id:
        resolved_job_id = int(env_job_id)
    else:
        resolved_job_id = find_job_id_by_name(client, job_name=job_name)

    logger.info("Triggering Databricks job | job_id=%s", resolved_job_id)
    run = client.jobs.run_now_and_wait(
        job_id=resolved_job_id,
        timeout=timedelta(minutes=timeout_minutes),
    )

    state = run.state
    result_state = state.result_state if state else None
    state_message = state.state_message if state else ""

    if result_state != RunResultState.SUCCESS:
        raise RuntimeError(
            f"Databricks job run failed | job_id={resolved_job_id} "
            f"| run_id={run.run_id} | result={result_state} | message={state_message}"
        )

    logger.info(
        "Databricks job succeeded | job_id=%s | run_id=%s",
        resolved_job_id,
        run.run_id,
    )
    return {
        "job_id": resolved_job_id,
        "run_id": run.run_id,
        "result_state": result_state.value,
        "run_page_url": run.run_page_url,
    }


if __name__ == "__main__":
    from dotenv import load_dotenv

    from etl.config.logging_config import setup_logging

    setup_logging()
    load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent.parent / ".env")
    summary = trigger_databricks_job()
    logger.info("Databricks job summary | %s", summary)
