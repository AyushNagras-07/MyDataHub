import math
import re
from datetime import datetime

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_FORMATS = ("%H:%M", "%H:%M:%S")
SECTION_KEYS = ("personal", "office", "learning", "finance", "food", "habits")


def _is_number(value):
    """Return True for finite int/float values, explicitly excluding booleans."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _is_int(value):
    """Return True for integer values, explicitly excluding booleans."""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_valid_time(value):
    """Return True if value is a valid HH:MM or HH:MM:SS string."""
    if not isinstance(value, str):
        return False
    for fmt in TIME_FORMATS:
        try:
            datetime.strptime(value, fmt)
            return True
        except ValueError:
            continue
    return False


def _extract_sections(data, errors):
    """Validate section types and return normalized dicts for present sections."""
    sections = {}
    for key in SECTION_KEYS:
        raw = data.get(key)
        if raw is None:
            sections[key] = {}
        elif isinstance(raw, dict):
            sections[key] = raw
        else:
            errors.append(f"{key} must be a JSON object")
            sections[key] = {}
    return sections


def _validate_numeric(
    section,
    field_path,
    key,
    errors,
    *,
    min_value=None,
    max_value=None,
    integer_only=False,
    custom_message=None,
):
    """Validate an optional numeric or integer field against inclusive bounds."""
    value = section.get(key)
    if value is None:
        return

    type_ok = _is_int(value) if integer_only else _is_number(value)
    below_min = min_value is not None and type_ok and value < min_value
    above_max = max_value is not None and type_ok and value > max_value

    if not type_ok or below_min or above_max:
        if custom_message:
            errors.append(custom_message.format(value=value))
        elif min_value is not None and max_value is not None:
            errors.append(
                f"{field_path} must be between {min_value} and {max_value}, got {value}"
            )
        elif min_value is not None:
            errors.append(f"{field_path} cannot be less than {min_value}, got {value}")
        else:
            errors.append(f"{field_path} is invalid, got {value}")


def validate_daily_data(data):
    """Validate parsed daily log payload and return (is_valid, errors)."""
    if not isinstance(data, dict):
        return False, ["Input data must be a JSON object"]

    errors = []

    log_date = data.get("log_date")
    if log_date is None:
        errors.append("log_date is required")
    elif not isinstance(log_date, str) or not DATE_PATTERN.fullmatch(log_date):
        errors.append(
            f"log_date must be a valid date in YYYY-MM-DD format, got {log_date}"
        )
    else:
        try:
            datetime.strptime(log_date, "%Y-%m-%d")
        except ValueError:
            errors.append(
                f"log_date must be a valid date in YYYY-MM-DD format, got {log_date}"
            )

    sections = _extract_sections(data, errors)
    personal = sections["personal"]
    office = sections["office"]
    learning = sections["learning"]
    finance = sections["finance"]
    food = sections["food"]
    habits = sections["habits"]

    # personal
    for time_key in ("wake_up_time", "sleep_time"):
        time_val = personal.get(time_key)
        if time_val is not None and not _is_valid_time(time_val):
            errors.append(
                f"personal.{time_key} must be in HH:MM or HH:MM:SS format, got {time_val}"
            )

    _validate_numeric(
        personal, "personal.mood", "mood", errors, min_value=1, max_value=5, integer_only=True
    )

    # office
    _validate_numeric(
        office, "office.hours_worked", "hours_worked", errors, min_value=0, max_value=24
    )

    # learning
    _validate_numeric(
        learning, "learning.study_hours", "study_hours", errors, min_value=0, max_value=24
    )

    # finance
    _validate_numeric(
        finance,
        "finance.daily_expense",
        "daily_expense",
        errors,
        min_value=0,
        custom_message="finance.daily_expense cannot be negative, got {value}",
    )
    _validate_numeric(
        finance,
        "finance.income_received",
        "income_received",
        errors,
        min_value=0,
        custom_message="finance.income_received cannot be negative, got {value}",
    )

    # food
    _validate_numeric(
        food,
        "food.tea_coffee_count",
        "tea_coffee_count",
        errors,
        min_value=0,
        max_value=20,
        integer_only=True,
    )

    # habits
    for bool_key in ("bath_taken", "hair_washed", "hair_oil_applied", "exercise_done"):
        if bool_key in habits and not isinstance(habits[bool_key], bool):
            errors.append(
                f"habits.{bool_key} must be a boolean, got {habits[bool_key]}"
            )

    _validate_numeric(
        habits, "habits.pushups", "pushups", errors, min_value=0, max_value=1000, integer_only=True
    )
    _validate_numeric(
        habits,
        "habits.reading_pages",
        "reading_pages",
        errors,
        min_value=0,
        max_value=10000,
        integer_only=True,
    )

    return len(errors) == 0, errors
