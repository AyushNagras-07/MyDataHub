SECTION_KEYS = ("personal", "office", "learning", "finance", "food", "habits")


def transform_daily_data(data):
    """Normalize a daily log dictionary so all expected top-level sections exist."""
    if not isinstance(data, dict):
        raise TypeError("Transformation input must be a dictionary")

    normalized = {"log_date": data.get("log_date")}

    for section in SECTION_KEYS:
        value = data.get(section)
        if value is None:
            normalized[section] = {}
        elif isinstance(value, dict):
            normalized[section] = value
        else:
            raise TypeError(f"Section '{section}' must be a dictionary")

    return normalized
