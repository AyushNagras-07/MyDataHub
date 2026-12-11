import ast
from pathlib import Path
from unittest.mock import patch

from etl.orchestration.pipeline_tasks import (
    task_run_postgres_etl,
    task_sync_adls_to_databricks,
    task_trigger_databricks_job,
    task_upload_raw_to_adls,
)


def test_pipeline_tasks_delegate_to_etl_modules():
    with patch("etl.orchestration.pipeline_tasks.upload_raw_json_files", return_value={"uploaded": ["a.json"], "skipped": []}) as mock_adls, \
         patch("etl.orchestration.pipeline_tasks.run_pipeline") as mock_pg, \
         patch("etl.orchestration.pipeline_tasks.sync_adls_to_databricks_volume", return_value={"synced": ["a.json"], "skipped": []}) as mock_bridge, \
         patch("etl.orchestration.pipeline_tasks.trigger_databricks_job", return_value={"result_state": "SUCCESS"}) as mock_dbx:

        assert task_upload_raw_to_adls() == {"uploaded": ["a.json"], "skipped": []}
        task_run_postgres_etl()
        assert task_sync_adls_to_databricks() == {"synced": ["a.json"], "skipped": []}
        assert task_trigger_databricks_job() == {"result_state": "SUCCESS"}

        mock_adls.assert_called_once()
        mock_pg.assert_called_once()
        mock_bridge.assert_called_once()
        mock_dbx.assert_called_once()


def test_airflow_dag_file_has_valid_syntax_and_expected_tasks():
    dag_path = Path(__file__).resolve().parent.parent / "airflow" / "dags" / "mydatahub_daily_pipeline.py"
    source = dag_path.read_text(encoding="utf-8")
    ast.parse(source)

    for expected in (
        'dag_id="mydatahub_daily_pipeline"',
        "catchup=False",
        "max_active_runs=1",
        'task_id="upload_raw_to_adls"',
        'task_id="run_postgres_etl"',
        'task_id="sync_adls_to_databricks_volume"',
        'task_id="trigger_databricks_medallion_job"',
    ):
        assert expected in source
