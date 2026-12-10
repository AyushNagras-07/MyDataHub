import hashlib
import logging
import os
from pathlib import Path

from azure.core.exceptions import (
    ResourceNotFoundError,
    ServiceRequestError,
    ServiceResponseError,
)
from azure.identity import ClientSecretCredential
from azure.storage.filedatalake import DataLakeServiceClient

from etl.config.settings import MAX_RETRY_ATTEMPTS, RAW_FOLDER, RETRY_DELAY
from etl.utils.retry import retry_operation

logger = logging.getLogger(__name__)

RETRYABLE_AZURE_ERRORS = (
    ServiceRequestError,
    ServiceResponseError,
)


def _compute_sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def get_adls_file_system_client():
    """Create an ADLS Gen2 FileSystemClient authenticated via Entra ID Service Principal."""
    account_name = os.getenv("AZURE_STORAGE_ACCOUNT_NAME", "").strip()
    container_name = os.getenv("AZURE_STORAGE_CONTAINER", "").strip()
    tenant_id = os.getenv("AZURE_TENANT_ID", "").strip()
    client_id = os.getenv("AZURE_CLIENT_ID", "").strip()
    client_secret = os.getenv("AZURE_CLIENT_SECRET", "").strip()

    missing = [
        name
        for name, val in (
            ("AZURE_STORAGE_ACCOUNT_NAME", account_name),
            ("AZURE_STORAGE_CONTAINER", container_name),
            ("AZURE_TENANT_ID", tenant_id),
            ("AZURE_CLIENT_ID", client_id),
            ("AZURE_CLIENT_SECRET", client_secret),
        )
        if not val
    ]
    if missing:
        raise ValueError(f"Missing Azure ADLS environment variables: {', '.join(missing)}")

    credential = ClientSecretCredential(
        tenant_id=tenant_id,
        client_id=client_id,
        client_secret=client_secret,
    )
    service_client = DataLakeServiceClient(
        account_url=f"https://{account_name}.dfs.core.windows.net",
        credential=credential,
    )
    return service_client.get_file_system_client(file_system=container_name)


def list_adls_files(fs_client, directory_path: str) -> list[str]:
    """Return non-directory file paths under directory_path in ADLS Gen2."""
    return sorted(
        path.name
        for path in fs_client.get_paths(path=directory_path, recursive=True)
        if not path.is_directory
    )


def download_adls_file(fs_client, remote_path: str) -> bytes:
    """Download and return raw bytes for remote_path from ADLS Gen2."""
    file_client = fs_client.get_file_client(remote_path)

    def _download():
        return file_client.download_file().readall()

    return retry_operation(
        _download,
        max_attempts=MAX_RETRY_ATTEMPTS,
        delay=RETRY_DELAY,
        retry_exceptions=RETRYABLE_AZURE_ERRORS,
    )


def upload_file_if_changed(fs_client, local_path, remote_path: str) -> str:
    """Upload local_path to remote_path only when missing or SHA-256 content changed."""
    payload = Path(local_path).read_bytes()
    local_hash = _compute_sha256(payload)
    file_client = fs_client.get_file_client(remote_path)

    try:
        props = file_client.get_file_properties()
        remote_metadata = props.metadata or {}
        if remote_metadata.get("sha256") == local_hash:
            logger.info("ADLS skip (unchanged sha256) | remote=%s", remote_path)
            return "skipped"
    except ResourceNotFoundError:
        pass

    def _upload():
        file_client.upload_data(
            payload,
            overwrite=True,
            metadata={"sha256": local_hash},
        )

    retry_operation(
        _upload,
        max_attempts=MAX_RETRY_ATTEMPTS,
        delay=RETRY_DELAY,
        retry_exceptions=RETRYABLE_AZURE_ERRORS,
    )
    logger.info("ADLS upload complete | remote=%s", remote_path)
    return "uploaded"


def upload_raw_json_files(
    raw_folder=RAW_FOLDER,
    remote_dir: str = "raw/daily_json",
    fs_client=None,
) -> dict[str, list[str]]:
    """Idempotently upload all *.json files from raw_folder into ADLS Gen2 remote_dir."""
    client = fs_client or get_adls_file_system_client()
    prefix = remote_dir.strip("/")
    uploaded = []
    skipped = []

    for json_path in sorted(Path(raw_folder).glob("*.json")):
        remote_path = f"{prefix}/{json_path.name}" if prefix else json_path.name
        outcome = upload_file_if_changed(client, json_path, remote_path)
        if outcome == "uploaded":
            uploaded.append(json_path.name)
        else:
            skipped.append(json_path.name)

    return {"uploaded": uploaded, "skipped": skipped}


if __name__ == "__main__":
    from dotenv import load_dotenv

    from etl.config.logging_config import setup_logging

    setup_logging()
    load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent.parent / ".env")
    summary = upload_raw_json_files()
    logger.info("ADLS raw sync summary | %s", summary)
