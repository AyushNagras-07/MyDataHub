"""Sync raw JSON files from Azure ADLS Gen2 into a Databricks Unity Catalog Volume."""

import io
import logging
import os
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound

from etl.load.adls_loader import (
    download_adls_file,
    get_adls_file_system_client,
    list_adls_files,
)

logger = logging.getLogger(__name__)

DEFAULT_ADLS_RAW_DIR = "raw/daily_json"
DEFAULT_DATABRICKS_VOLUME_DIR = "/Volumes/workspace/mydatahub/raw_landing"


def get_databricks_client() -> WorkspaceClient:
    """Create a Databricks WorkspaceClient authenticated with PAT from environment."""
    host = os.getenv("DATABRICKS_HOST", "").strip().rstrip("/")
    token = os.getenv("DATABRICKS_TOKEN", "").strip()
    if not host or not token:
        raise ValueError("DATABRICKS_HOST and DATABRICKS_TOKEN must be set.")
    return WorkspaceClient(host=host, token=token, auth_type="pat")


def _list_volume_filenames(workspace_client: WorkspaceClient, volume_dir: str) -> set[str]:
    try:
        entries = workspace_client.files.list_directory_contents(volume_dir)
    except NotFound:
        return set()
    return {
        Path(entry.path).name
        for entry in entries
        if not entry.is_directory and entry.path
    }


def sync_adls_to_databricks_volume(
    adls_dir: str = DEFAULT_ADLS_RAW_DIR,
    volume_dir: str = DEFAULT_DATABRICKS_VOLUME_DIR,
    overwrite: bool = False,
    fs_client=None,
    workspace_client: WorkspaceClient | None = None,
) -> dict[str, list[str]]:
    """Copy *.json files from ADLS Gen2 adls_dir into Databricks Volume volume_dir."""
    adls_client = fs_client or get_adls_file_system_client()
    db_client = workspace_client or get_databricks_client()

    existing_names = set() if overwrite else _list_volume_filenames(db_client, volume_dir)
    adls_files = [p for p in list_adls_files(adls_client, adls_dir) if p.endswith(".json")]

    synced = []
    skipped = []
    target_dir = volume_dir.rstrip("/")

    for remote_path in adls_files:
        file_name = Path(remote_path).name
        if not overwrite and file_name in existing_names:
            skipped.append(file_name)
            continue

        content = download_adls_file(adls_client, remote_path)
        target_path = f"{target_dir}/{file_name}"
        db_client.files.upload(target_path, io.BytesIO(content), overwrite=True)
        logger.info("Synced ADLS -> Databricks Volume | %s -> %s", remote_path, target_path)
        synced.append(file_name)

    return {"synced": synced, "skipped": skipped}


if __name__ == "__main__":
    from dotenv import load_dotenv

    from etl.config.logging_config import setup_logging

    setup_logging()
    load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent.parent / ".env")
    result = sync_adls_to_databricks_volume()
    logger.info("ADLS -> Databricks Volume sync complete | %s", result)
