from unittest.mock import patch

from etl.pipeline import process_file


@patch("etl.pipeline.retry_operation")
@patch("etl.pipeline.transform_daily_data")
@patch("etl.pipeline.validate_daily_data")
@patch("etl.pipeline.extract_daily_data")
def test_process_file_success(
    mock_extract,
    mock_validate,
    mock_transform,
    mock_retry
):

    mock_extract.return_value = {
        "log_date": "2026-08-13"
    }

    mock_validate.return_value = (True, [])

    mock_transform.return_value = {
        "log_date": "2026-08-13"
    }

    result = process_file(
        "dummy_file.json",
        pipeline_run_id=1
    )

    assert result is True

from etl import pipeline


def test_run_pipeline_moves_successful_file(
    tmp_path,
    monkeypatch
):

    raw_folder = tmp_path / "raw"
    processed_folder = tmp_path / "processed"
    failed_folder = tmp_path / "failed"

    raw_folder.mkdir()
    processed_folder.mkdir()
    failed_folder.mkdir()

    test_file = raw_folder / "test.json"

    test_file.write_text(
        '{"log_date": "2026-09-01"}'
    )

    monkeypatch.setattr(
        pipeline,
        "RAW_FOLDER",
        raw_folder
    )

    monkeypatch.setattr(
        pipeline,
        "PROCESSED_FOLDER",
        processed_folder
    )

    monkeypatch.setattr(
        pipeline,
        "FAILED_FOLDER",
        failed_folder
    )

    monkeypatch.setattr(
        pipeline,
        "create_pipeline_run",
        lambda: 1
    )

    monkeypatch.setattr(
        pipeline,
        "complete_pipeline_run",
        lambda **kwargs: None
    )

    monkeypatch.setattr(
        pipeline,
        "process_file",
        lambda file_path, pipeline_run_id: True
    )

    pipeline.run_pipeline()

    assert not test_file.exists()

    assert (
        processed_folder / "test.json"
    ).exists()

    assert not (
        failed_folder / "test.json"
    ).exists()

def test_run_pipeline_moves_failed_file(
    tmp_path,
    monkeypatch
):

    # Temporary folders
    raw_folder = tmp_path / "raw"
    processed_folder = tmp_path / "processed"
    failed_folder = tmp_path / "failed"

    raw_folder.mkdir()
    processed_folder.mkdir()
    failed_folder.mkdir()

    # Create test JSON file
    test_file = raw_folder / "test.json"

    test_file.write_text(
        '{"log_date": "2026-09-01"}'
    )

    # Replace pipeline folders
    monkeypatch.setattr(
        pipeline,
        "RAW_FOLDER",
        raw_folder
    )

    monkeypatch.setattr(
        pipeline,
        "PROCESSED_FOLDER",
        processed_folder
    )

    monkeypatch.setattr(
        pipeline,
        "FAILED_FOLDER",
        failed_folder
    )

    monkeypatch.setattr(
        pipeline,
        "create_pipeline_run",
        lambda: 1
    )

    monkeypatch.setattr(
        pipeline,
        "complete_pipeline_run",
        lambda **kwargs: None
    )

    # Mock failed processing
    monkeypatch.setattr(
        pipeline,
        "process_file",
        lambda file_path, pipeline_run_id: False
    )

    # Run pipeline
    pipeline.run_pipeline()

    # Assertions
    assert not test_file.exists()

    assert (
        failed_folder / "test.json"
    ).exists()

    assert not (
        processed_folder / "test.json"
    ).exists()

def test_run_pipeline_with_empty_raw_folder(
    tmp_path,
    monkeypatch
):

    raw_folder = tmp_path / "raw"
    processed_folder = tmp_path / "processed"
    failed_folder = tmp_path / "failed"

    raw_folder.mkdir()
    processed_folder.mkdir()
    failed_folder.mkdir()

    monkeypatch.setattr(
        pipeline,
        "RAW_FOLDER",
        raw_folder
    )

    monkeypatch.setattr(
        pipeline,
        "PROCESSED_FOLDER",
        processed_folder
    )

    monkeypatch.setattr(
        pipeline,
        "FAILED_FOLDER",
        failed_folder
    )

    monkeypatch.setattr(
        pipeline,
        "create_pipeline_run",
        lambda: 1
    )

    monkeypatch.setattr(
        pipeline,
        "complete_pipeline_run",
        lambda **kwargs: None
    )

    pipeline.run_pipeline()

    assert list(processed_folder.iterdir()) == []
    assert list(failed_folder.iterdir()) == []

def test_run_pipeline_finalizes_failed_run_on_exception(
    tmp_path,
    monkeypatch
):
    from etl import pipeline

    raw_folder = tmp_path / "raw"
    processed_folder = tmp_path / "processed"
    failed_folder = tmp_path / "failed"

    raw_folder.mkdir()
    processed_folder.mkdir()
    failed_folder.mkdir()

    test_file = raw_folder / "test.json"
    test_file.write_text("{}")

    monkeypatch.setattr(
        pipeline,
        "RAW_FOLDER",
        raw_folder
    )

    monkeypatch.setattr(
        pipeline,
        "PROCESSED_FOLDER",
        processed_folder
    )

    monkeypatch.setattr(
        pipeline,
        "FAILED_FOLDER",
        failed_folder
    )

    monkeypatch.setattr(
        pipeline,
        "create_pipeline_run",
        lambda: 1
    )

    monkeypatch.setattr(
        pipeline,
        "process_file",
        lambda file_path, pipeline_run_id: True
    )

    def failing_move_file(source, destination):
        raise RuntimeError("simulated pipeline failure")

    monkeypatch.setattr(
        pipeline,
        "move_file",
        failing_move_file
    )

    finalized = {}

    def mock_complete_pipeline_run(**kwargs):
        finalized.update(kwargs)

    monkeypatch.setattr(
        pipeline,
        "complete_pipeline_run",
        mock_complete_pipeline_run
    )

    try:
        pipeline.run_pipeline()
        assert False, "run_pipeline should raise RuntimeError"
    except RuntimeError as error:
        assert str(error) == "simulated pipeline failure"

    assert finalized["pipeline_run_id"] == 1
    assert finalized["status"] == "FAILED"
    assert finalized["total_files"] == 1
    assert finalized["successful_files"] == 0
    assert finalized["failed_files"] == 0
    assert finalized["execution_time"] >= 0


def test_run_pipeline_handles_destination_filename_collision(tmp_path, monkeypatch):
    raw_folder = tmp_path / "raw"
    processed_folder = tmp_path / "processed"
    failed_folder = tmp_path / "failed"

    raw_folder.mkdir()
    processed_folder.mkdir()
    failed_folder.mkdir()

    (processed_folder / "2026-09-01.json").write_text('{"existing": true}')
    test_file = raw_folder / "2026-09-01.json"
    test_file.write_text('{"log_date": "2026-09-01"}')

    monkeypatch.setattr(pipeline, "RAW_FOLDER", raw_folder)
    monkeypatch.setattr(pipeline, "PROCESSED_FOLDER", processed_folder)
    monkeypatch.setattr(pipeline, "FAILED_FOLDER", failed_folder)
    monkeypatch.setattr(pipeline, "create_pipeline_run", lambda: 1)
    monkeypatch.setattr(pipeline, "complete_pipeline_run", lambda **kwargs: None)
    monkeypatch.setattr(pipeline, "process_file", lambda file_path, pipeline_run_id: True)

    pipeline.run_pipeline()

    assert not test_file.exists()
    archived_files = sorted(p.name for p in processed_folder.iterdir())
    assert len(archived_files) == 2
    assert "2026-09-01.json" in archived_files


def test_process_file_continues_when_audit_db_error_recording_fails(tmp_path, monkeypatch):
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{not valid json")

    def failing_record_error(**kwargs):
        raise RuntimeError("audit DB unreachable")

    monkeypatch.setattr(pipeline, "record_pipeline_error", failing_record_error)

    result = process_file(bad_file, pipeline_run_id=1)

    assert result is False
