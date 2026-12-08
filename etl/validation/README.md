# Validation

Business-rule validation that runs after extraction and before transformation — the `VALIDATION` stage in `pipeline.py`. This is hand-written range/format checking, not JSON-Schema or a validation library.

## `daily_validation.py`

`validate_daily_data(data)` returns `(is_valid: bool, errors: list[str])`. It never raises — a validation failure is a normal return value, which is why `process_file()` handles it as an explicit `if not valid:` branch rather than via the stage's `try/except`.

Two behaviors worth knowing:

- **Only `log_date` is required to exist.** Every other field is checked with `data.get(...)`, and a missing field is skipped rather than treated as an error — validation only rejects a field that is present and out of range or the wrong type.
- **All violations are collected**, not just the first one. A file with four separate problems produces four separate messages in `errors`.

## Validation Rules

| Field | Rule | Error condition |
|---|---|---|
| `log_date` | Must match `^\d{4}-\d{2}-\d{2}$` and be a valid calendar date | Missing or wrong format |
| `personal.wake_up_time`, `sleep_time` | Must match `HH:MM` or `HH:MM:SS` when present | Invalid time string or non-string |
| `personal.mood` | Integer `1 <= mood <= 5` | Out of range, non-integer, or boolean |
| `office.hours_worked` | `0 <= hours_worked <= 24` | Out of range, non-numeric, or boolean |
| `learning.study_hours` | `0 <= study_hours <= 24` | Out of range, non-numeric, or boolean |
| `finance.daily_expense` | `>= 0` | Negative, non-numeric, or boolean |
| `finance.income_received` | `>= 0` | Negative, non-numeric, or boolean |
| `food.tea_coffee_count` | Integer `0 <= count <= 20` | Out of range, non-integer, or boolean |
| `habits.bath_taken`, `hair_washed`, `hair_oil_applied`, `exercise_done` | Boolean when key is present | Non-boolean or `null` |
| `habits.pushups` | Integer `0 <= pushups <= 1000` | Out of range, non-integer, or boolean |
| `habits.reading_pages` | Integer `0 <= pages <= 10000` | Out of range, non-integer, or boolean |

`_is_number(n)` accepts finite `int` or `float` values and explicitly rejects `bool` (since `bool` is a subclass of `int` in Python). `_is_int(n)` is used for columns stored as `SMALLINT` in PostgreSQL.

## Validation vs. Database Constraints

All numeric thresholds align with the database `CHECK` constraints, except `habits.reading_pages`, which caps at `10000` in validation while `chk_reading_pages` checks `>= 0` (bounded by `SMALLINT` max `32767`).

`tests/integration/test_postgres_loader.py::test_load_rollback_on_database_error` calls `load_daily_data()` directly with `mood=9`, bypassing `validate_daily_data()` entirely, to confirm that the database's `CHECK` constraints act as a safety net independent of application validation — PostgreSQL raises `CheckViolation`, and the loader's transaction rolls back cleanly (see [load/README.md](../load/README.md)).
