import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from azure.core.exceptions import ResourceNotFoundError
from databricks.sdk.service.jobs import RunResultState
from databricks.sdk.service.sql import StatementState

from ai.analytics_service import answer_question
from ai.gold_client import execute_gold_query
from etl import pipeline
from etl.load.adls_databricks_bridge import sync_adls_to_databricks_volume
from etl.load.adls_loader import upload_raw_json_files
from etl.load.databricks_job_runner import trigger_databricks_job


def test_end_to_end_pipeline_cloud_lakehouse_and_ai_flow(tmp_path, monkeypatch):
    """Exercise full flow: raw JSON -> ADLS -> local ETL -> Databricks sync/job -> AI Gold insight."""
    raw_dir = tmp_path / "raw"
    processed_dir = tmp_path / "processed"
    failed_dir = tmp_path / "failed"
    raw_dir.mkdir()
    processed_dir.mkdir()
    failed_dir.mkdir()

    valid_payload = {
        "log_date": "2026-09-10",
        "personal": {"mood": 5, "wake_up_time": "07:00"},
        "office": {"hours_worked": 8.0},
        "learning": {"study_hours": 2.5},
        "finance": {"daily_expense": 150, "income_received": 0},
        "habits": {"exercise_done": True, "pushups": 40},
    }
    invalid_payload = {
        "log_date": "2026-09-11",
        "personal": {"mood": 9},
        "office": {"hours_worked": 30},
    }

    (raw_dir / "2026-09-10.json").write_text(json.dumps(valid_payload), encoding="utf-8")
    (raw_dir / "2026-09-11.json").write_text(json.dumps(invalid_payload), encoding="utf-8")

    # In-memory ADLS mock supporting SHA-256 idempotency + download
    adls_store: dict[str, tuple[bytes, dict]] = {}

    def make_adls_file_client(remote_path: str):
        fc = MagicMock()

        def get_props():
            if remote_path not in adls_store:
                raise ResourceNotFoundError("not found")
            return SimpleNamespace(metadata=adls_store[remote_path][1])

        def upload(data, overwrite=True, metadata=None):
            adls_store[remote_path] = (data, metadata or {})

        def download():
            return SimpleNamespace(readall=lambda: adls_store[remote_path][0])

        fc.get_file_properties.side_effect = get_props
        fc.upload_data.side_effect = upload
        fc.download_file.side_effect = download
        return fc

    fs_client = MagicMock()
    fs_client.get_file_client.side_effect = make_adls_file_client
    fs_client.get_paths.side_effect = lambda path, recursive=True: [
        SimpleNamespace(name=k, is_directory=False) for k in sorted(adls_store)
    ]

    # 1. ADLS raw upload + idempotent rerun
    first_upload = upload_raw_json_files(raw_folder=raw_dir, fs_client=fs_client)
    second_upload = upload_raw_json_files(raw_folder=raw_dir, fs_client=fs_client)
    assert first_upload == {"uploaded": ["2026-09-10.json", "2026-09-11.json"], "skipped": []}
    assert second_upload == {"uploaded": [], "skipped": ["2026-09-10.json", "2026-09-11.json"]}

    # 2. Local ETL batch (real extract, validate, transform, file routing; mocked Postgres)
    monkeypatch.setattr(pipeline, "RAW_FOLDER", raw_dir)
    monkeypatch.setattr(pipeline, "PROCESSED_FOLDER", processed_dir)
    monkeypatch.setattr(pipeline, "FAILED_FOLDER", failed_dir)
    monkeypatch.setattr(pipeline, "create_pipeline_run", lambda: 42)

    recorded_errors = []
    completed_runs = []
    loaded_days = []

    monkeypatch.setattr(
        pipeline,
        "record_pipeline_error",
        lambda **kwargs: recorded_errors.append(kwargs),
    )
    monkeypatch.setattr(
        pipeline,
        "complete_pipeline_run",
        lambda **kwargs: completed_runs.append(kwargs),
    )
    monkeypatch.setattr(
        pipeline,
        "load_daily_data",
        lambda data, user_id: loaded_days.append((user_id, data["log_date"])),
    )

    pipeline.run_pipeline()

    assert (processed_dir / "2026-09-10.json").exists()
    assert (failed_dir / "2026-09-11.json").exists()
    assert loaded_days == [(1, "2026-09-10")]
    assert len(recorded_errors) == 1
    assert recorded_errors[0]["stage"] == "VALIDATION"
    assert completed_runs[0]["status"] == "PARTIAL_SUCCESS"
    assert completed_runs[0]["successful_files"] == 1
    assert completed_runs[0]["failed_files"] == 1

    # 3. Databricks Volume sync + multi-task Job trigger + Gold AI query
    db_client = MagicMock()
    db_client.files.list_directory_contents.return_value = []
    db_client.jobs.list.return_value = [
        SimpleNamespace(job_id=511, settings=SimpleNamespace(name="mydatahub-medallion-pipeline"))
    ]
    db_client.jobs.run_now_and_wait.return_value = SimpleNamespace(
        run_id=9001,
        run_page_url="https://example.databricks.com/run/9001",
        state=SimpleNamespace(result_state=RunResultState.SUCCESS, state_message=""),
    )
    db_client.statement_execution.execute_statement.return_value = SimpleNamespace(
        status=SimpleNamespace(state=StatementState.SUCCEEDED, error=None),
        manifest=SimpleNamespace(
            schema=SimpleNamespace(
                columns=[
                    SimpleNamespace(name="log_date", type_name=SimpleNamespace(value="DATE")),
                    SimpleNamespace(name="mood", type_name=SimpleNamespace(value="INT")),
                ]
            )
        ),
        result=SimpleNamespace(data_array=[["2026-09-10", "5"]]),
    )

    sync_res = sync_adls_to_databricks_volume(fs_client=fs_client, workspace_client=db_client)
    assert sync_res == {"synced": ["2026-09-10.json", "2026-09-11.json"], "skipped": []}

    job_res = trigger_databricks_job(workspace_client=db_client)
    assert job_res["result_state"] == "SUCCESS"

    llm_replies = iter([
        ("gemini", '{"action": "sql", "sql": "SELECT log_date, mood FROM gold_daily_metrics"}'),
        ("gemini", "On 2026-09-10 your mood was 5."),
    ])
    ai_res = answer_question(
        "What was my mood on 2026-09-10?",
        executor=lambda sql: execute_gold_query(sql, warehouse_id="wh-1", workspace_client=db_client),
        llm_fn=lambda p, s: next(llm_replies),
    )

    assert ai_res.source_tool == "validated_gold_sql"
    assert ai_res.row_count == 1
    assert ai_res.rows == [{"log_date": "2026-09-10", "mood": 5}]
    assert "5" in ai_res.answer
