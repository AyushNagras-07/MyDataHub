from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from azure.core.exceptions import ResourceNotFoundError, ServiceResponseError

from etl.load.adls_loader import (
    _compute_sha256,
    get_adls_file_system_client,
    upload_file_if_changed,
    upload_raw_json_files,
)


def test_get_adls_client_raises_on_missing_env(monkeypatch):
    for key in (
        "AZURE_STORAGE_ACCOUNT_NAME",
        "AZURE_STORAGE_CONTAINER",
        "AZURE_TENANT_ID",
        "AZURE_CLIENT_ID",
        "AZURE_CLIENT_SECRET",
    ):
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(ValueError, match="Missing Azure ADLS environment variables"):
        get_adls_file_system_client()


def test_upload_file_if_changed_uploads_when_missing(tmp_path):
    sample = tmp_path / "2026-08-14.json"
    payload = b'{"log_date": "2026-08-14"}'
    sample.write_bytes(payload)

    file_client = MagicMock()
    file_client.get_file_properties.side_effect = ResourceNotFoundError("not found")
    fs_client = MagicMock()
    fs_client.get_file_client.return_value = file_client

    outcome = upload_file_if_changed(fs_client, sample, "raw/daily_json/2026-08-14.json")

    assert outcome == "uploaded"
    file_client.upload_data.assert_called_once_with(
        payload,
        overwrite=True,
        metadata={"sha256": _compute_sha256(payload)},
    )


def test_upload_file_if_changed_skips_when_sha256_matches(tmp_path):
    sample = tmp_path / "2026-08-14.json"
    payload = b'{"log_date": "2026-08-14"}'
    sample.write_bytes(payload)

    file_client = MagicMock()
    file_client.get_file_properties.return_value = SimpleNamespace(
        metadata={"sha256": _compute_sha256(payload)}
    )
    fs_client = MagicMock()
    fs_client.get_file_client.return_value = file_client

    outcome = upload_file_if_changed(fs_client, sample, "raw/daily_json/2026-08-14.json")

    assert outcome == "skipped"
    file_client.upload_data.assert_not_called()


def test_upload_file_if_changed_retries_transient_azure_error(tmp_path, monkeypatch):
    monkeypatch.setattr("etl.load.adls_loader.RETRY_DELAY", 0)

    sample = tmp_path / "2026-08-14.json"
    sample.write_bytes(b"{}")

    file_client = MagicMock()
    file_client.get_file_properties.side_effect = ResourceNotFoundError("not found")
    file_client.upload_data.side_effect = [ServiceResponseError("timeout"), None]
    fs_client = MagicMock()
    fs_client.get_file_client.return_value = file_client

    outcome = upload_file_if_changed(fs_client, sample, "raw/daily_json/2026-08-14.json")

    assert outcome == "uploaded"
    assert file_client.upload_data.call_count == 2


def test_upload_raw_json_files_summarizes_uploaded_and_skipped(tmp_path):
    file1 = tmp_path / "2026-08-14.json"
    file2 = tmp_path / "2026-08-15.json"
    file1.write_bytes(b'{"day": 14}')
    file2.write_bytes(b'{"day": 15}')

    fc1 = MagicMock()
    fc1.get_file_properties.return_value = SimpleNamespace(
        metadata={"sha256": _compute_sha256(b'{"day": 14}')}
    )
    fc2 = MagicMock()
    fc2.get_file_properties.side_effect = ResourceNotFoundError("not found")

    fs_client = MagicMock()
    fs_client.get_file_client.side_effect = lambda path: fc1 if "14" in path else fc2

    summary = upload_raw_json_files(raw_folder=tmp_path, fs_client=fs_client)

    assert summary == {"uploaded": ["2026-08-15.json"], "skipped": ["2026-08-14.json"]}
