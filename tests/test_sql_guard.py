import pytest

from ai.sql_guard import SQLValidationError, validate_gold_sql


def test_accepts_bare_gold_table_and_appends_limit():
    safe = validate_gold_sql("SELECT log_date, mood FROM gold_daily_metrics ORDER BY log_date DESC")
    assert safe == (
        "SELECT log_date, mood FROM workspace.mydatahub.gold_daily_metrics "
        "ORDER BY log_date DESC LIMIT 100"
    )


def test_accepts_cte_with_qualified_gold_table_and_explicit_limit():
    sql = """
    WITH recent AS (
        SELECT log_date, net_cashflow
        FROM workspace.mydatahub.gold_daily_metrics
    )
    SELECT * FROM recent LIMIT 5
    """
    safe = validate_gold_sql(sql)
    assert "workspace.mydatahub.gold_daily_metrics" in safe
    assert safe.endswith("LIMIT 5")


@pytest.mark.parametrize(
    "bad_sql",
    [
        "",
        "   ",
        "DROP TABLE workspace.mydatahub.gold_daily_metrics",
        "DELETE FROM workspace.mydatahub.gold_daily_metrics WHERE user_id = 1",
        "UPDATE workspace.mydatahub.gold_daily_metrics SET mood = 5",
        "INSERT INTO workspace.mydatahub.gold_daily_metrics VALUES (1)",
        "MERGE INTO workspace.mydatahub.gold_daily_metrics USING gold_weekly_summary ON 1=1 WHEN MATCHED THEN DELETE",
        "SELECT * FROM gold_daily_metrics; DROP TABLE silver_daily_logs",
        "SELECT * FROM gold_daily_metrics -- comment",
        "SELECT * FROM gold_daily_metrics /* comment */",
        "SELECT * FROM bronze_daily_logs",
        "SELECT * FROM workspace.mydatahub.silver_daily_logs",
        "SELECT * FROM workspace.mydatahub.quarantine_daily_logs",
        "SELECT * FROM daily_logs",
        "SELECT * FROM users",
        "SELECT * FROM information_schema.tables",
        "SELECT special_note FROM gold_daily_metrics",
        "SELECT email FROM gold_daily_metrics",
        "SELECT * FROM gold_daily_metrics WHERE mood = 'unclosed",
        "SELECT * FROM gold_daily_metrics LIMIT 500",
        "SELECT * FROM gold_daily_metrics LIMIT 0",
    ],
)
def test_rejects_unsafe_or_disallowed_queries(bad_sql):
    with pytest.raises(SQLValidationError):
        validate_gold_sql(bad_sql)
