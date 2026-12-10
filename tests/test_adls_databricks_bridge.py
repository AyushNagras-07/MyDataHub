from types import SimpleNamespace
from unittest.mock import MagicMock

from databricks.sdk.errors import NotFound

from etl.load.adls_databricks_bridge import sync_adls_to_databricks_volume


def test_sync_adls_to_databricks_skips_existing_and_uploads_new():
    fs_client = MagicMock()
    fs_client.get_paths.return_value = [
        SimpleNamespace(name="raw/daily_json", is_directory=True),
        SimpleNamespace(name="raw/daily_json/2026-08-14.json", is_directory=False),
        SimpleNamespace(name="raw/daily_json/2026-08-15.json", is_directory=False),
    ]
    file_client = MagicMock()
    file_client.download_file.return_value.readall.return_value = b'{"log_date": "2026-08-15"}'
    fs_client.get_file_client.return_value = file_client

    workspace_client = MagicMock()
    workspace_client.files.list_directory_contents.return_value = [
        SimpleNamespace(path="/Volumes/workspace/mydatahub/raw_landing/2026-08-14.json", is_directory=False)
    ]

    result = sync_adls_to_databricks_volume(
        fs_client=fs_client,
        workspace_client=workspace_client,
    )

    assert result == {"synced": ["2026-08-15.json"], "skipped": ["2026-08-14.json"]}
    workspace_client.files.upload.assert_called_once()
    upload_args = workspace_client.files.upload.call_args
    assert upload_args.args[0] == "/Volumes/workspace/mydatahub/raw_landing/2026-08-15.json"


def test_sync_adls_to_databricks_handles_missing_volume_dir():
    fs_client = MagicMock()
    fs_client.get_paths.return_value = [
        SimpleNamespace(name="raw/daily_json/2026-08-14.json", is_directory=False),
    ]
    file_client = MagicMock()
    file_client.download_file.return_value.readall.return_value = b'{"log_date": "2026-08-14"}'
    fs_client.get_file_client.return_value = file_client

    workspace_client = MagicMock()
    workspace_client.files.list_directory_contents.side_effect = NotFound("empty")

    result = sync_adls_to_databricks_volume(
        fs_client=fs_client,
        workspace_client=workspace_client,
    )

    assert result == {"synced": ["2026-08-14.json"], "skipped": []}
    workspace_client.files.upload.assert_called_once()
