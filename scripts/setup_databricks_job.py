"""Create or update the 3-task MyDataHub Medallion Databricks Job idempotently."""

import os
from pathlib import Path

from databricks.sdk.service.jobs import JobSettings, NotebookTask, Source, Task, TaskDependency
from dotenv import load_dotenv

from etl.load.adls_databricks_bridge import get_databricks_client
from etl.load.databricks_job_runner import DEFAULT_JOB_NAME


def build_medallion_tasks(notebook_dir: str) -> list[Task]:
    """Define Bronze -> Silver -> Gold dependent Serverless notebook tasks."""
    base = notebook_dir.rstrip("/")
    return [
        Task(
            task_key="bronze_ingest",
            description="Ingest unseen raw daily JSONs into bronze_daily_logs",
            notebook_task=NotebookTask(
                notebook_path=f"{base}/01_bronze_ingest",
                source=Source.WORKSPACE,
            ),
            max_retries=1,
        ),
        Task(
            task_key="silver_transform",
            depends_on=[TaskDependency(task_key="bronze_ingest")],
            description="Deduplicate, DQ-validate, quarantine, and MERGE INTO silver_daily_logs",
            notebook_task=NotebookTask(
                notebook_path=f"{base}/02_silver_transform",
                source=Source.WORKSPACE,
            ),
            max_retries=1,
        ),
        Task(
            task_key="gold_analytics",
            depends_on=[TaskDependency(task_key="silver_transform")],
            description="Refresh Gold metrics, weekly/monthly summaries, and habit streaks",
            notebook_task=NotebookTask(
                notebook_path=f"{base}/03_gold_analytics",
                source=Source.WORKSPACE,
            ),
            max_retries=1,
        ),
    ]


def ensure_medallion_job(job_name: str = DEFAULT_JOB_NAME) -> int:
    """Create or reset the multi-task Databricks Job and return its job_id."""
    repo_root = Path(__file__).resolve().parent.parent
    load_dotenv(dotenv_path=repo_root / ".env")

    client = get_databricks_client()

    notebook_dir = os.getenv("DATABRICKS_NOTEBOOK_DIR", "").strip()
    if not notebook_dir:
        me = client.current_user.me()
        notebook_dir = f"/Workspace/Users/{me.user_name}"

    tasks = build_medallion_tasks(notebook_dir)
    existing = [
        job
        for job in client.jobs.list(name=job_name)
        if job.settings and job.settings.name == job_name and job.job_id is not None
    ]

    if existing:
        job_id = existing[0].job_id
        client.jobs.reset(
            job_id=job_id,
            new_settings=JobSettings(
                name=job_name,
                tasks=tasks,
                max_concurrent_runs=1,
            ),
        )
        print(f"Updated Databricks job '{job_name}' (job_id={job_id})")
        return job_id

    created = client.jobs.create(
        name=job_name,
        tasks=tasks,
        max_concurrent_runs=1,
    )
    print(f"Created Databricks job '{job_name}' (job_id={created.job_id})")
    return created.job_id


if __name__ == "__main__":
    ensure_medallion_job()
