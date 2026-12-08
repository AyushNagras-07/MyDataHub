from etl.validation.daily_validation import validate_daily_data


def test_valid_daily_data():

    data = {
        "log_date": "2026-08-09",

        "personal": {
            "mood": 3
        },

        "office": {
            "hours_worked": 8
        },

        "learning": {
            "study_hours": 2
        },

        "finance": {
            "daily_expense": 200,
            "income_received": 0
        },

        "food": {
            "tea_coffee_count": 2
        },

        "habits": {
            "pushups": 30,
            "reading_pages": 10
        }
    }

    valid, errors = validate_daily_data(data)

    assert valid is True
    assert errors == []

def test_invalid_mood():

    data1 = {
    "log_date": "2026-08-09",

        "personal": {
            "mood": 9
        }
    }

    valid, errors = validate_daily_data(data1)

    assert valid is False
    assert len(errors) == 1
    assert "mood" in errors[0]

def test_negative_expense():

    data = {
        "log_date": "2026-08-09",

        "finance": {
            "daily_expense": -100
        }
    }

    valid, errors = validate_daily_data(data)

    assert valid is False
    assert len(errors) == 1
    assert "daily_expense" in errors[0]

def test_multiple_validation_errors():

    data = {
        "log_date": "2026-08-09",

        "personal": {
            "mood": 9
        },

        "office": {
            "hours_worked": 30
        },

        "learning": {
            "study_hours": -5
        },

        "finance": {
            "daily_expense": -100
        }
    }

    valid, errors = validate_daily_data(data)

    assert valid is False
    assert len(errors) == 4

def test_invalid_calendar_date():
    data = {
        "log_date": "2026-13-45"
    }

    valid, errors = validate_daily_data(data)

    assert valid is False
    assert any("log_date" in error for error in errors)

def test_invalid_day_for_month():
    data = {
        "log_date": "2026-02-31"
    }

    valid, errors = validate_daily_data(data)

    assert valid is False
    assert any("log_date" in error for error in errors)

def test_valid_date():
    data = {
        "log_date": "2026-09-27"
    }

    valid, errors = validate_daily_data(data)

    assert valid is True
    assert errors == []


def test_boolean_rejected_for_numeric_fields():
    data = {
        "log_date": "2026-09-27",
        "personal": {"mood": True},
        "office": {"hours_worked": False},
        "habits": {"pushups": True},
    }

    valid, errors = validate_daily_data(data)

    assert valid is False
    assert len(errors) == 3


def test_non_dict_input_and_null_sections():
    valid_list, errors_list = validate_daily_data(["not", "an", "object"])
    assert valid_list is False
    assert errors_list == ["Input data must be a JSON object"]

    valid_nulls, errors_nulls = validate_daily_data({
        "log_date": "2026-09-27",
        "personal": None,
        "habits": None,
    })
    assert valid_nulls is True
    assert errors_nulls == []


def test_invalid_section_type_rejected():
    valid, errors = validate_daily_data({
        "log_date": "2026-09-27",
        "personal": ["unexpected"],
    })

    assert valid is False
    assert any("personal must be a JSON object" in e for e in errors)


def test_invalid_time_format_and_non_integer_counts():
    valid, errors = validate_daily_data({
        "log_date": "2026-09-27",
        "personal": {"wake_up_time": "25:99", "mood": 3.5},
        "food": {"tea_coffee_count": 2.5},
    })

    assert valid is False
    assert len(errors) == 3


def test_invalid_habit_boolean_rejected():
    valid, errors = validate_daily_data({
        "log_date": "2026-09-27",
        "habits": {"bath_taken": None, "exercise_done": "yes"},
    })

    assert valid is False
    assert len(errors) == 2
