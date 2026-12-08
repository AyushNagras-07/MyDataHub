import logging
import os
import psycopg2

logger = logging.getLogger(__name__)


def get_connection():
    """Open and return a PostgreSQL connection from environment variables."""
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 5432)),
        database=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
    )


def load_daily_log(cursor, data, user_id):
    """Upsert parent daily_logs row for (user_id, log_date) and return its id."""
    cursor.execute(
        """
        INSERT INTO daily_logs
        (
            user_id,
            log_date
        )
        VALUES (%s, %s)

        ON CONFLICT (user_id, log_date)
        DO UPDATE SET
            updated_at = CURRENT_TIMESTAMP

        RETURNING id;
        """,
        (
            user_id,
            data["log_date"],
        ),
    )

    daily_log_id = cursor.fetchone()[0]
    return daily_log_id


def load_personal_log(cursor, daily_log_id, data):
    """Upsert personal_logs for the given daily_log_id."""
    personal = data.get("personal") or {}

    cursor.execute(
        """
        INSERT INTO personal_logs
        (
            daily_log_id,
            wake_up_time,
            sleep_time,
            mood,
            special_note
        )
        VALUES (%s, %s, %s, %s, %s)

        ON CONFLICT (daily_log_id)
        DO UPDATE SET
            wake_up_time = EXCLUDED.wake_up_time,
            sleep_time = EXCLUDED.sleep_time,
            mood = EXCLUDED.mood,
            special_note = EXCLUDED.special_note;
        """,
        (
            daily_log_id,
            personal.get("wake_up_time"),
            personal.get("sleep_time"),
            personal.get("mood"),
            personal.get("special_note"),
        ),
    )


def load_office_log(cursor, daily_log_id, data):
    """Upsert office_logs for the given daily_log_id."""
    office = data.get("office") or {}

    cursor.execute(
        """
        INSERT INTO office_logs
        (
            daily_log_id,
            hours_worked,
            main_work_completed,
            office_learnings
        )
        VALUES (%s, %s, %s, %s)

        ON CONFLICT (daily_log_id)
        DO UPDATE SET
            hours_worked = EXCLUDED.hours_worked,
            main_work_completed = EXCLUDED.main_work_completed,
            office_learnings = EXCLUDED.office_learnings;
        """,
        (
            daily_log_id,
            office.get("hours_worked"),
            office.get("main_work_completed"),
            office.get("office_learnings"),
        ),
    )


def load_learning_log(cursor, daily_log_id, data):
    """Upsert learning_logs for the given daily_log_id."""
    learning = data.get("learning") or {}

    cursor.execute(
        """
        INSERT INTO learning_logs
        (
            daily_log_id,
            topic_learned,
            study_hours,
            project_progress
        )
        VALUES (%s, %s, %s, %s)

        ON CONFLICT (daily_log_id)
        DO UPDATE SET
            topic_learned = EXCLUDED.topic_learned,
            study_hours = EXCLUDED.study_hours,
            project_progress = EXCLUDED.project_progress;
        """,
        (
            daily_log_id,
            learning.get("topic_learned"),
            learning.get("study_hours"),
            learning.get("project_progress"),
        ),
    )


def load_finance_log(cursor, daily_log_id, data):
    """Upsert finance_logs for the given daily_log_id."""
    finance = data.get("finance") or {}

    cursor.execute(
        """
        INSERT INTO finance_logs
        (
            daily_log_id,
            daily_expense,
            income_received
        )
        VALUES (%s, %s, %s)

        ON CONFLICT (daily_log_id)
        DO UPDATE SET
            daily_expense = EXCLUDED.daily_expense,
            income_received = EXCLUDED.income_received;
        """,
        (
            daily_log_id,
            finance.get("daily_expense"),
            finance.get("income_received"),
        ),
    )


def load_food_log(cursor, daily_log_id, data):
    """Upsert food_logs for the given daily_log_id."""
    food = data.get("food") or {}

    cursor.execute(
        """
        INSERT INTO food_logs
        (
            daily_log_id,
            breakfast,
            lunch,
            dinner,
            tea_coffee_count
        )
        VALUES (%s, %s, %s, %s, %s)

        ON CONFLICT (daily_log_id)
        DO UPDATE SET
            breakfast = EXCLUDED.breakfast,
            lunch = EXCLUDED.lunch,
            dinner = EXCLUDED.dinner,
            tea_coffee_count = EXCLUDED.tea_coffee_count;
        """,
        (
            daily_log_id,
            food.get("breakfast"),
            food.get("lunch"),
            food.get("dinner"),
            food.get("tea_coffee_count"),
        ),
    )


def _bool_or_default(mapping, key, default=False):
    value = mapping.get(key)
    return default if value is None else bool(value)


def load_habit_log(cursor, daily_log_id, data):
    """Upsert habit_logs for the given daily_log_id."""
    habits = data.get("habits") or {}

    cursor.execute(
        """
        INSERT INTO habit_logs
        (
            daily_log_id,
            bath_taken,
            hair_washed,
            hair_oil_applied,
            exercise_done,
            pushups,
            reading_pages
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)

        ON CONFLICT (daily_log_id)
        DO UPDATE SET
            bath_taken = EXCLUDED.bath_taken,
            hair_washed = EXCLUDED.hair_washed,
            hair_oil_applied = EXCLUDED.hair_oil_applied,
            exercise_done = EXCLUDED.exercise_done,
            pushups = EXCLUDED.pushups,
            reading_pages = EXCLUDED.reading_pages;
        """,
        (
            daily_log_id,
            _bool_or_default(habits, "bath_taken", False),
            _bool_or_default(habits, "hair_washed", False),
            _bool_or_default(habits, "hair_oil_applied", False),
            _bool_or_default(habits, "exercise_done", False),
            habits.get("pushups"),
            habits.get("reading_pages"),
        ),
    )


TOPIC_LOADERS = (
    ("personal", "personal_logs", load_personal_log),
    ("office", "office_logs", load_office_log),
    ("learning", "learning_logs", load_learning_log),
    ("finance", "finance_logs", load_finance_log),
    ("food", "food_logs", load_food_log),
    ("habits", "habit_logs", load_habit_log),
)


def load_daily_data(data, user_id):
    """Load daily_logs and all non-empty topic sections inside a single transaction."""
    try:
        connection = get_connection()
    except Exception as error:
        logger.error("LOAD failed | database connection | reason=%s", error)
        raise

    cursor = None
    current_table = "daily_logs"
    try:
        cursor = connection.cursor()
        daily_log_id = load_daily_log(cursor, data, user_id)

        # Skip empty sections so partial daily updates do not overwrite existing topic rows with NULLs.
        for section_key, table_name, loader_fn in TOPIC_LOADERS:
            if data.get(section_key):
                current_table = table_name
                loader_fn(cursor, daily_log_id, data)

        connection.commit()
        logger.info("Daily data loaded successfully | daily_log_id=%s", daily_log_id)

    except Exception as error:
        connection.rollback()
        logger.error("LOAD failed | table=%s | reason=%s", current_table, error)
        logger.error("Load failed. Transaction rolled back.")
        raise

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()
