"""Grounded AI analytics service over curated MyDataHub Gold datasets."""

from dataclasses import dataclass
import json
import logging
import re
from typing import Any, Callable

from ai.gold_client import QueryResult, execute_gold_query
from ai.llm_client import LLMError, generate_text
from ai.sql_guard import SQLValidationError, validate_gold_sql
from ai.tools import CURATED_TOOLS, GOLD_SCHEMA_REFERENCE

logger = logging.getLogger(__name__)

PLANNER_SYSTEM_PROMPT = f"""
You are a read-only Data Analytics planner for MyDataHub.
Given a user question, choose the best retrieval action as a single JSON object (no markdown fences):
- Prefer a curated tool when it fits:
  {{"action": "tool", "tool": "get_daily_metrics" | "get_weekly_summary" | "get_monthly_summary" | "get_habit_streaks"}}
- Or provide a single read-only Spark SQL SELECT query over ONLY the Gold tables below:
  {{"action": "sql", "sql": "SELECT ... FROM workspace.mydatahub.gold_... LIMIT 50"}}

Rules:
- NEVER query bronze, silver, quarantine, users, or special_note.
- NEVER output INSERT, UPDATE, DELETE, DROP, ALTER, or multiple statements.
- Always return valid JSON only.

{GOLD_SCHEMA_REFERENCE}
""".strip()

SYNTHESIS_SYSTEM_PROMPT = """
You are MyDataHub's personal Data Analyst.
Answer the user's question using ONLY the retrieved Gold dataset rows provided in JSON.
Rules:
1. Never invent, estimate, or extrapolate numbers not present in the retrieved rows.
2. If the retrieved rows do not contain enough data to answer part of the question, explicitly say so.
3. Highlight clear trends, averages, or anomalies concisely and cite exact dates/values from the data.
""".strip()


@dataclass
class AnalyticsResponse:
    """Traceable response containing the natural-language insight and backing Gold data."""

    question: str
    answer: str
    source_tool: str
    executed_sql: str
    row_count: int
    rows: list[dict[str, Any]]
    llm_provider: str
    fallback_used: bool = False


def _route_question_deterministically(question: str) -> str:
    q = question.lower()
    if any(word in q for word in ("streak", "habit", "exercise", "pushup", "bath")):
        return "get_habit_streaks"
    if any(word in q for word in ("month", "monthly")):
        return "get_monthly_summary"
    if any(word in q for word in ("week", "weekly")):
        return "get_weekly_summary"
    return "get_daily_metrics"


def _parse_json_plan(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    fence_match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not fence_match:
        raise ValueError("No JSON object found in planner response.")
    return json.loads(fence_match.group(0))


def _format_deterministic_summary(question: str, result: QueryResult, reason: str) -> str:
    if result.row_count == 0:
        return (
            f"No rows were returned from the Gold dataset ({reason}). "
            f"Executed SQL: {result.sql}"
        )
    preview_rows = result.rows[:5]
    lines = [
        f"Grounded summary from Gold data ({result.row_count} row(s), {reason}):",
    ]
    for row in preview_rows:
        summary_pairs = ", ".join(f"{k}={v}" for k, v in row.items() if v is not None)
        lines.append(f"- {summary_pairs}")
    if result.row_count > len(preview_rows):
        lines.append(f"... ({result.row_count - len(preview_rows)} additional row(s) omitted)")
    return "\n".join(lines)


def answer_question(
    question: str,
    executor: Callable[[str], QueryResult] = execute_gold_query,
    llm_fn: Callable[[str, str], tuple[str, str]] = generate_text,
) -> AnalyticsResponse:
    """Answer a natural-language analytics question grounded in validated Gold data."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question must be a non-empty string.")

    clean_question = question.strip()
    source_tool = _route_question_deterministically(clean_question)
    planned_sql: str | None = None
    provider_used = "deterministic"
    fallback_used = False

    # Step 1: Ask LLM to choose a curated tool or safe Gold SQL, falling back safely on errors.
    try:
        provider_used, raw_plan = llm_fn(clean_question, PLANNER_SYSTEM_PROMPT)
        plan = _parse_json_plan(raw_plan)
        if plan.get("action") == "tool" and plan.get("tool") in CURATED_TOOLS:
            source_tool = plan["tool"]
        elif plan.get("action") == "sql" and isinstance(plan.get("sql"), str):
            planned_sql = validate_gold_sql(plan["sql"])
            source_tool = "validated_gold_sql"
    except (LLMError, SQLValidationError, ValueError, json.JSONDecodeError) as exc:
        logger.warning(
            "Planner fallback to deterministic routing | reason=%s | tool=%s",
            exc,
            source_tool,
        )
        fallback_used = True

    # Step 2: Execute validated SQL or curated Gold tool (read-only).
    if planned_sql is not None:
        result = executor(planned_sql)
    else:
        result = CURATED_TOOLS[source_tool](executor=executor)

    # Step 3: Synthesize grounded natural-language insight citing retrieved Gold rows.
    synthesis_prompt = (
        f"User question: {clean_question}\n\n"
        f"Source tool: {source_tool}\n"
        f"Executed SQL: {result.sql}\n"
        f"Row count: {result.row_count}\n"
        f"Retrieved Gold rows (JSON):\n{json.dumps(result.rows, default=str, indent=2)}"
    )

    try:
        provider_used, answer = llm_fn(synthesis_prompt, SYNTHESIS_SYSTEM_PROMPT)
    except LLMError as exc:
        logger.warning("Synthesis fallback triggered | reason=%s", exc)
        fallback_used = True
        provider_used = "deterministic-fallback"
        answer = _format_deterministic_summary(
            clean_question,
            result,
            reason=f"LLM unavailable: {exc}",
        )

    return AnalyticsResponse(
        question=clean_question,
        answer=answer,
        source_tool=source_tool,
        executed_sql=result.sql,
        row_count=result.row_count,
        rows=result.rows,
        llm_provider=provider_used,
        fallback_used=fallback_used,
    )
