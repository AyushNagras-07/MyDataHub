"""Curated read-only analytical tools over MyDataHub Gold Delta tables."""

from typing import Callable

from ai.gold_client import QueryResult, execute_gold_query

GOLD_SCHEMA_REFERENCE = """
Available read-only Gold tables in workspace.mydatahub:
1. workspace.mydatahub.gold_daily_metrics
   Columns: user_id, log_date, mood, hours_worked, study_hours, daily_expense, income_received,
            net_cashflow, rolling_7d_avg_mood, rolling_7d_avg_study_hours, cumulative_expense,
            exercise_done, pushups, reading_pages
2. workspace.mydatahub.gold_weekly_summary
   Columns: user_id, week_start, days_logged, total_office_hours, avg_office_hours,
            total_study_hours, avg_study_hours, avg_mood, total_expense, total_income,
            total_tea_coffee, avg_tea_coffee, total_pushups, exercise_days, bath_days,
            total_reading_pages
3. workspace.mydatahub.gold_monthly_summary
   Columns: user_id, month_start, days_logged, total_office_hours, avg_office_hours,
            total_study_hours, avg_study_hours, avg_mood, total_expense, total_income,
            total_tea_coffee, avg_tea_coffee, total_pushups, exercise_days, bath_days,
            total_reading_pages
4. workspace.mydatahub.gold_habit_streaks
   Columns: user_id, streak_start, streak_end, streak_length, longest_streak
""".strip()


def get_daily_metrics(limit: int = 30, executor: Callable[[str], QueryResult] = execute_gold_query) -> QueryResult:
    """Fetch recent daily KPIs, rolling 7-day averages, and cumulative spend."""
    bounded = max(1, min(int(limit), 100))
    sql = (
        "SELECT log_date, mood, hours_worked, study_hours, daily_expense, income_received, "
        "net_cashflow, rolling_7d_avg_mood, rolling_7d_avg_study_hours, cumulative_expense, "
        "exercise_done, pushups, reading_pages "
        f"FROM workspace.mydatahub.gold_daily_metrics ORDER BY log_date DESC LIMIT {bounded}"
    )
    return executor(sql)


def get_weekly_summary(limit: int = 12, executor: Callable[[str], QueryResult] = execute_gold_query) -> QueryResult:
    """Fetch weekly aggregated metrics ordered newest first."""
    bounded = max(1, min(int(limit), 100))
    sql = (
        "SELECT week_start, days_logged, total_office_hours, avg_office_hours, "
        "total_study_hours, avg_study_hours, avg_mood, total_expense, total_income, "
        "total_tea_coffee, total_pushups, exercise_days, bath_days, total_reading_pages "
        f"FROM workspace.mydatahub.gold_weekly_summary ORDER BY week_start DESC LIMIT {bounded}"
    )
    return executor(sql)


def get_monthly_summary(limit: int = 12, executor: Callable[[str], QueryResult] = execute_gold_query) -> QueryResult:
    """Fetch monthly aggregated metrics ordered newest first."""
    bounded = max(1, min(int(limit), 100))
    sql = (
        "SELECT month_start, days_logged, total_office_hours, avg_office_hours, "
        "total_study_hours, avg_study_hours, avg_mood, total_expense, total_income, "
        "total_tea_coffee, total_pushups, exercise_days, bath_days, total_reading_pages "
        f"FROM workspace.mydatahub.gold_monthly_summary ORDER BY month_start DESC LIMIT {bounded}"
    )
    return executor(sql)


def get_habit_streaks(limit: int = 20, executor: Callable[[str], QueryResult] = execute_gold_query) -> QueryResult:
    """Fetch exercise streak intervals and longest streak."""
    bounded = max(1, min(int(limit), 100))
    sql = (
        "SELECT streak_start, streak_end, streak_length, longest_streak "
        f"FROM workspace.mydatahub.gold_habit_streaks ORDER BY streak_start DESC LIMIT {bounded}"
    )
    return executor(sql)


CURATED_TOOLS = {
    "get_daily_metrics": get_daily_metrics,
    "get_weekly_summary": get_weekly_summary,
    "get_monthly_summary": get_monthly_summary,
    "get_habit_streaks": get_habit_streaks,
}
