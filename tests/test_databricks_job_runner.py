from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from databricks.sdk.service.jobs import RunResultState

from etl.load.databricks_job_runner import find_job_id_by_name, trigger_databricks_job
from scripts.setup_databricks_job import build_medallion_tasks


def test_build_medallion_tasks_chains_bronze_silver_gold():
    tasks = build_medallion_tasks("/Workspace/Users/demo@example.com/")
    assert [t.task_key for t in tasks] == [
        "bronze_ingest",
        "silver_transform",
        "gold_analytics",
    ]
    assert tasks[0].depends_on is None
    assert [d.task_key for d in tasks[1].depends_on] == ["bronze_ingest"]
    assert [d.task_key for d in tasks[2].depends_on] == ["silver_transform"]
    assert tasks[0].notebook_task.notebook_path == "/Workspace/Users/demo@example.com/01_bronze_ingest"


def test_find_job_id_by_name_returns_exact_match():
    client = MagicMock()
    client.jobs.list.return_value = [
        SimpleNamespace(job_id=10, settings=SimpleNamespace(name="other-job")),
        SimpleNamespace(job_id=42, settings=SimpleNamespace(name="mydatahub-medallion-pipeline")),
    ]

    assert find_job_id_by_name(client) == 42


def test_find_job_id_by_name_raises_when_missing():
    client = MagicMock()
    client.jobs.list.return_value = []

    with pytest.raises(LookupError, match="Databricks job not found"):
        find_job_id_by_name(client, "missing-job")


def test_trigger_databricks_job_succeeds(monkeypatch):
    monkeypatch.delenv("DATABRICKS_JOB_ID", raising=False)
    client = MagicMock()
    client.jobs.list.return_value = [
        SimpleNamespace(job_id=99, settings=SimpleNamespace(name="mydatahub-medallion-pipeline")),
    ]
    client.jobs.run_now_and_wait.return_value = SimpleNamespace(
        run_id=501,
        run_page_url="https://example.databricks.com/run/501",
        state=SimpleNamespace(result_state=RunResultState.SUCCESS, state_message=""),
    )

    result = trigger_databricks_job(timeout_minutes=10, workspace_client=client)

    assert result == {
        "job_id": 99,
        "run_id": 501,
        "result_state": "SUCCESS",
        "run_page_url": "https://example.databricks.com/run/501",
    }
    client.jobs.run_now_and_wait.assert_called_once_with(
        job_id=99,
        timeout=timedelta(minutes=10),
    )


def test_trigger_databricks_job_raises_on_failed_state(monkeypatch):
    monkeypatch.setenv("DATABRICKS_JOB_ID", "77")
    client = MagicMock()
    client.jobs.run_now_and_wait.return_value = SimpleNamespace(
        run_id=502,
        run_page_url="https://example.databricks.com/run/502",
        state=SimpleNamespace(result_state=RunResultState.FAILED, state_message="notebook error"),
    )

    with pytest.raises(RuntimeError, match="Databricks job run failed"):
        trigger_databricks_job(workspace_client=client)
