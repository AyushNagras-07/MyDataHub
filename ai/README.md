# Grounded AI Gold Analytics (`ai/`)

Read-only natural-language analytics over MyDataHub's curated Databricks **Gold** Delta tables (`workspace.mydatahub.gold_*`), powered by free-tier LLMs (**Google Gemini Free Tier** or **Groq**) with deterministic fallback.

## Components

| Module | Responsibility |
|---|---|
| [sql_guard.py](./sql_guard.py) | Validates queries as single-statement `SELECT`/`WITH` SQL against the 4 allowlisted Gold tables (`gold_daily_metrics`, `gold_weekly_summary`, `gold_monthly_summary`, `gold_habit_streaks`), blocking DDL/DML, comments, non-Gold layers, `special_note`/PII, and enforcing `LIMIT <= 100`. |
| [gold_client.py](./gold_client.py) | Executes validated SQL via Databricks Statement Execution API on `Serverless Starter Warehouse` and coerces returned values. |
| [tools.py](./tools.py) | Curated analytical queries (`get_daily_metrics`, `get_weekly_summary`, `get_monthly_summary`, `get_habit_streaks`). |
| [llm_client.py](./llm_client.py) | Free-tier Gemini (`gemini-3.5-flash-lite`) / Groq REST client with exponential backoff retry on HTTP `429` / `5xx`. |
| [analytics_service.py](./analytics_service.py) | Two-step planner + grounded synthesis returning an `AnalyticsResponse` with exact SQL, row count, and rows used. |
| [ask.py](./ask.py) | CLI entry point: `python -m ai.ask "Summarize my weekly mood and study hours"`. |
