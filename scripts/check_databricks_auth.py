"""Verify Databricks REST API authentication and inspect Free Edition capabilities."""

import os
from pathlib import Path

from databricks.sdk import WorkspaceClient
from dotenv import load_dotenv


def load_databricks_config():
    """Load DATABRICKS_HOST and DATABRICKS_TOKEN from repo .env or environment."""
    repo_root = Path(__file__).resolve().parent.parent
    load_dotenv(dotenv_path=repo_root / ".env")

    host = os.getenv("DATABRICKS_HOST", "").strip().rstrip("/")
    token = os.getenv("DATABRICKS_TOKEN", "").strip()

    if not host or not token:
        raise ValueError(
            "DATABRICKS_HOST and DATABRICKS_TOKEN must be set in .env or environment."
        )
    return host, token


def check_databricks_workspace():
    """Authenticate and print non-secret workspace capability summary."""
    host, token = load_databricks_config()
    client = WorkspaceClient(host=host, token=token, auth_type="pat")

    me = client.current_user.me()
    print(f"Authenticated user: {me.user_name} (active={me.active})")
    print(f"Workspace host: {host}")

    catalogs = [c.name for c in client.catalogs.list()]
    print(f"Catalogs: {catalogs}")

    if "workspace" in catalogs:
        schemas = [s.name for s in client.schemas.list(catalog_name="workspace")]
        print(f"Schemas in 'workspace': {schemas}")

        if "mydatahub" in schemas:
            volumes = [
                v.name
                for v in client.volumes.list(
                    catalog_name="workspace", schema_name="mydatahub"
                )
            ]
            print(f"Volumes in 'workspace.mydatahub': {volumes}")

            if "raw_landing" in volumes:
                files = [
                    f.path
                    for f in client.files.list_directory_contents(
                        "/Volumes/workspace/mydatahub/raw_landing"
                    )
                ]
                print(f"Files in raw_landing: {files}")

    for label, probe in (
        ("Jobs API", lambda: [j.settings.name for j in client.jobs.list()]),
        ("SQL Warehouses API", lambda: [w.name for w in client.warehouses.list()]),
    ):
        try:
            items = probe()
            print(f"{label}: accessible ({len(items)} items: {items})")
        except Exception as exc:
            print(f"{label}: restricted or error ({type(exc).__name__}: {exc})")


if __name__ == "__main__":
    check_databricks_workspace()
