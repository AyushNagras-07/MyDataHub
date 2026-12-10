"""Verify Azure ADLS Gen2 authentication and RBAC permissions via Entra ID."""

import os
from pathlib import Path

from azure.identity import ClientSecretCredential
from azure.storage.filedatalake import DataLakeServiceClient
from dotenv import load_dotenv


def load_azure_config():
    """Load ADLS Gen2 and Entra ID Service Principal settings from .env or env."""
    repo_root = Path(__file__).resolve().parent.parent
    load_dotenv(dotenv_path=repo_root / ".env")

    required_keys = (
        "AZURE_STORAGE_ACCOUNT_NAME",
        "AZURE_STORAGE_CONTAINER",
        "AZURE_TENANT_ID",
        "AZURE_CLIENT_ID",
        "AZURE_CLIENT_SECRET",
    )
    config = {k: os.getenv(k, "").strip() for k in required_keys}
    missing = [k for k, v in config.items() if not v]
    if missing:
        raise ValueError(f"Missing required Azure env variables: {', '.join(missing)}")
    return config


def check_adls_connection():
    """Authenticate via Service Principal RBAC and verify read/write/delete access."""
    cfg = load_azure_config()
    account_name = cfg["AZURE_STORAGE_ACCOUNT_NAME"]
    container_name = cfg["AZURE_STORAGE_CONTAINER"]
    account_url = f"https://{account_name}.dfs.core.windows.net"

    credential = ClientSecretCredential(
        tenant_id=cfg["AZURE_TENANT_ID"],
        client_id=cfg["AZURE_CLIENT_ID"],
        client_secret=cfg["AZURE_CLIENT_SECRET"],
    )
    service_client = DataLakeServiceClient(account_url=account_url, credential=credential)
    fs_client = service_client.get_file_system_client(file_system=container_name)

    paths = [p.name for p in fs_client.get_paths(recursive=False)]
    print(f"Connected to ADLS Gen2: {account_url}/{container_name}")
    print(f"Top-level directories/paths: {paths}")

    probe_path = "logs/_rbac_healthcheck.txt"
    file_client = fs_client.get_file_client(probe_path)
    file_client.upload_data(b"mydatahub-rbac-ok", overwrite=True)
    downloaded = file_client.download_file().readall().decode("utf-8")
    file_client.delete_file()
    print(f"RBAC write/read/delete verified ({probe_path} -> '{downloaded}')")


if __name__ == "__main__":
    check_adls_connection()
