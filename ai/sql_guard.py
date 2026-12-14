"""Read-only SQL validator restricting AI-generated queries to curated Gold tables."""

import re

GOLD_CATALOG = "workspace"
GOLD_SCHEMA = "mydatahub"

ALLOWED_GOLD_TABLES = frozenset(
    {
        "gold_daily_metrics",
        "gold_weekly_summary",
        "gold_monthly_summary",
        "gold_habit_streaks",
    }
)

FORBIDDEN_KEYWORDS = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "ALTER",
        "CREATE",
        "TRUNCATE",
        "REPLACE",
        "MERGE",
        "GRANT",
        "REVOKE",
        "EXEC",
        "EXECUTE",
        "CALL",
        "COPY",
        "VACUUM",
        "RESTORE",
        "OPTIMIZE",
        "DESCRIBE",
        "SHOW",
        "USE",
        "SET",
        "PUT",
        "REMOVE",
    }
)

BLOCKED_IDENTIFIERS = frozenset(
    {
        "special_note",
        "email",
        "password",
        "token",
        "secret",
        "bronze_daily_logs",
        "silver_daily_logs",
        "quarantine_daily_logs",
        "daily_logs",
        "personal_logs",
        "office_logs",
        "learning_logs",
        "finance_logs",
        "food_logs",
        "habit_logs",
        "users",
        "pipeline_runs",
        "pipeline_errors",
        "information_schema",
    }
)

MAX_ROW_LIMIT = 100


class SQLValidationError(ValueError):
    """Raised when an AI-generated SQL query violates read-only or allowlist rules."""


def _strip_single_quoted_strings(sql: str) -> str:
    """Replace single-quoted string literals with placeholders, rejecting unclosed quotes."""
    out = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "'":
            out.append(" '' ")
            i += 1
            closed = False
            while i < n:
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    closed = True
                    i += 1
                    break
                i += 1
            if not closed:
                raise SQLValidationError("Unclosed string literal in SQL.")
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _extract_cte_names(cleaned_sql: str) -> set[str]:
    """Collect CTE aliases defined in WITH clauses."""
    if not re.match(r"^\s*WITH\b", cleaned_sql, flags=re.IGNORECASE):
        return set()
    cte_matches = re.findall(
        r"(?:^\s*WITH|,)\s*([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(",
        cleaned_sql,
        flags=re.IGNORECASE,
    )
    return {name.lower() for name in cte_matches}


def _normalize_table_name(raw_name: str) -> str:
    """Validate and qualify a referenced table name against ALLOWED_GOLD_TABLES."""
    unquoted = raw_name.replace("`", "").replace('"', "").strip()
    parts = [p.lower() for p in unquoted.split(".") if p]

    if len(parts) == 1:
        short_name = parts[0]
    elif len(parts) == 2 and parts[0] == GOLD_SCHEMA:
        short_name = parts[1]
    elif len(parts) == 3 and parts[0] == GOLD_CATALOG and parts[1] == GOLD_SCHEMA:
        short_name = parts[2]
    else:
        raise SQLValidationError(
            f"Table '{raw_name}' is outside allowlisted schema '{GOLD_CATALOG}.{GOLD_SCHEMA}'."
        )

    if short_name not in ALLOWED_GOLD_TABLES:
        raise SQLValidationError(
            f"Table '{raw_name}' is not in the Gold allowlist: {sorted(ALLOWED_GOLD_TABLES)}"
        )

    return f"{GOLD_CATALOG}.{GOLD_SCHEMA}.{short_name}"


def validate_gold_sql(sql: str, max_limit: int = MAX_ROW_LIMIT) -> str:
    """Validate a SQL query as single-statement read-only Gold SQL and enforce LIMIT."""
    if not isinstance(sql, str) or not sql.strip():
        raise SQLValidationError("SQL query must be a non-empty string.")

    normalized = sql.strip()
    if normalized.endswith(";"):
        normalized = normalized[:-1].strip()

    if not normalized:
        raise SQLValidationError("SQL query must not be empty.")

    if "--" in normalized or "/*" in normalized or "*/" in normalized:
        raise SQLValidationError("SQL comments are not allowed.")

    unquoted = _strip_single_quoted_strings(normalized)

    if ";" in unquoted:
        raise SQLValidationError("Multiple SQL statements are not allowed.")

    if not re.match(r"^(SELECT|WITH)\b", unquoted, flags=re.IGNORECASE):
        raise SQLValidationError("Only SELECT or WITH ... SELECT queries are allowed.")

    words = {w.upper() for w in re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", unquoted)}
    forbidden_found = sorted(words & FORBIDDEN_KEYWORDS)
    if forbidden_found:
        raise SQLValidationError(
            f"Forbidden SQL keyword(s) detected: {', '.join(forbidden_found)}"
        )

    lower_words = {w.lower() for w in words}
    blocked_found = sorted(lower_words & BLOCKED_IDENTIFIERS)
    if blocked_found:
        raise SQLValidationError(
            f"Access to restricted table or sensitive column is blocked: {', '.join(blocked_found)}"
        )

    cte_names = _extract_cte_names(unquoted)

    # Match table identifiers after FROM or JOIN, ignoring subquery openings "(SELECT ...)"
    table_refs = re.findall(
        r"\b(?:FROM|JOIN)\s+(?!\()([`\"]?[A-Za-z_][A-Za-z0-9_]*(?:[`\"]?\.[`\"]?[A-Za-z_][A-Za-z0-9_]*){0,2}[`\"]?)",
        unquoted,
        flags=re.IGNORECASE,
    )
    if not table_refs:
        raise SQLValidationError("Query must reference at least one allowlisted Gold table.")

    replacements: dict[str, str] = {}
    for ref in table_refs:
        plain = ref.replace("`", "").replace('"', "").lower()
        if plain in cte_names:
            continue
        qualified = _normalize_table_name(ref)
        replacements[ref] = qualified

    if not replacements:
        raise SQLValidationError("Query must read from an allowlisted Gold table.")

    # Qualify bare Gold table references so Databricks resolves workspace.mydatahub.* reliably.
    safe_sql = normalized
    for raw_ref in sorted(replacements, key=len, reverse=True):
        safe_sql = re.sub(
            rf"(?<![A-Za-z0-9_.]){re.escape(raw_ref)}(?![A-Za-z0-9_])",
            replacements[raw_ref],
            safe_sql,
        )

    limit_match = re.search(r"\bLIMIT\s+(\d+)\s*$", safe_sql, flags=re.IGNORECASE)
    if limit_match:
        limit_val = int(limit_match.group(1))
        if limit_val <= 0 or limit_val > max_limit:
            raise SQLValidationError(
                f"LIMIT must be between 1 and {max_limit}, got {limit_val}."
            )
    else:
        safe_sql = f"{safe_sql} LIMIT {max_limit}"

    return safe_sql
