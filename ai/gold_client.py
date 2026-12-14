"""Read-only Databricks SQL Warehouse client for MyDataHub Gold tables."""

from dataclasses import dataclass
import logging
import os
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

from ai.sql_guard import validate_gold_sql
from etl.config.settings import MAX_RETRY_ATTEMPTS, RETRY_DELAY
from etl.load.adls_databricks_bridge import get_databricks_client
from etl.utils.retry import retry_operation

logger = logging.getLogger(__name__)

DEFAULT_WAREHOUSE_NAME = "Serverless Starter Warehouse"


@dataclass
class QueryResult:
    """Structured result from a validated read-only Gold SQL query."""

    sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int


def resolve_warehouse_id(
    client: WorkspaceClient,
    warehouse_name: str = DEFAULT_WAREHOUSE_NAME,
) -> str:
    """Resolve DATABRICKS_WAREHOUSE_ID or find Serverless Starter Warehouse."""
    env_id = os.getenv("DATABRICKS_WAREHOUSE_ID", "").strip()
    if env_id:
        return env_id

    warehouses = list(client.warehouses.list())
    if not warehouses:
        raise LookupError("No Databricks SQL warehouses available in workspace.")

    for wh in warehouses:
        if wh.name == warehouse_name and wh.id:
            return wh.id

    if warehouses[0].id:
        return warehouses[0].id

    raise LookupError("Unable to resolve a Databricks SQL warehouse ID.")


def _coerce_value(raw_value: str | None, type_name: str | None) -> Any:
    """Convert Databricks string-encoded statement results into native Python values."""
    if raw_value is None:
        return None
    upper_type = (type_name or "").upper()
    if upper_type in {"INT", "INTEGER", "BIGINT", "SMALLINT", "TINYINT", "LONG"}:
        try:
            return int(raw_value)
        except ValueError:
            return raw_value
    if upper_type in {"DOUBLE", "FLOAT", "DECIMAL", "NUMERIC"}:
        try:
            return float(raw_value)
        except ValueError:
            return raw_value
    if upper_type == "BOOLEAN":
        return raw_value.lower() == "true"
    return raw_value


def execute_gold_query(
    sql: str,
    warehouse_id: str | None = None,
    workspace_client: WorkspaceClient | None = None,
    wait_timeout: str = "45s",
) -> QueryResult:
    """Validate SQL against the Gold allowlist and execute via Databricks SQL Warehouse."""
    safe_sql = validate_gold_sql(sql)
    client = workspace_client or get_databricks_client()
    resolved_wh_id = warehouse_id or resolve_warehouse_id(client)

    def _run():
        return client.statement_execution.execute_statement(
            warehouse_id=resolved_wh_id,
            statement=safe_sql,
            wait_timeout=wait_timeout,
        )

    response = retry_operation(
        _run,
        max_attempts=MAX_RETRY_ATTEMPTS,
        delay=RETRY_DELAY,
        retry_exceptions=(ConnectionError, TimeoutError),
    )

    state = response.status.state if response.status else None
    if state != StatementState.SUCCEEDED:
        error_msg = (
            response.status.error.message
            if response.status and response.status.error
            else f"Statement ended with state={state}"
        )
        raise RuntimeError(f"Databricks Gold query failed: {error_msg}")

    schema_cols = (
        response.manifest.schema.columns
        if response.manifest and response.manifest.schema and response.manifest.schema.columns
        else []
    )
    col_names = [col.name for col in schema_cols if col.name]
    col_types = [str(col.type_name.value if col.type_name else "") for col in schema_cols]

    raw_rows = (
        response.result.data_array
        if response.result and response.result.data_array
        else []
    )

    rows = [
        {
            col_names[idx]: _coerce_value(row[idx], col_types[idx] if idx < len(col_types) else None)
            for idx in range(len(col_names))
        }
        for row in raw_rows
    ]

    logger.info("Executed validated Gold query | rows=%s | sql=%s", len(rows), safe_sql)
    return QueryResult(
        sql=safe_sql,
        columns=col_names,
        rows=rows,
        row_count=len(rows),
    )
