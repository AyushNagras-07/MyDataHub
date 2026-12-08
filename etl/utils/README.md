# Utils

Two small, single-purpose helpers used by `pipeline.py`.

## `retry.py`

`retry_operation(operation, max_attempts=3, delay=2, retry_exceptions=(Exception,))` calls `operation()` (a zero-argument callable) and retries on matching `retry_exceptions`, with exponential backoff between attempts:

```
wait_time = delay * (2 ** (attempt - 1))
```

With the defaults used in `etl/config/settings.py` (`MAX_RETRY_ATTEMPTS=3`, `RETRY_DELAY=2`), a failing operation is attempted 3 times total, waiting 2s after the first failure and 4s after the second, before the original exception is re-raised on the third.

In the pipeline, this wraps `create_pipeline_run()` and `load_daily_data()` using `RETRYABLE_DB_ERRORS = (psycopg2.OperationalError, psycopg2.InterfaceError)`, since transient database connectivity errors may succeed on retry whereas deterministic validation/transform/constraint errors should fail immediately.

## `file_handler.py`

- `move_file(file_path, destination_folder)` creates the destination folder if it doesn't exist (`os.makedirs(..., exist_ok=True)`) and moves the file into it with `shutil.move`, raising `FileExistsError` on destination collision.
- `move_file_unique(file_path, destination_folder)` moves the file with a UTC timestamp suffix if a file with the same name already exists in `destination_folder`, used as a collision fallback by `pipeline.py` so reprocessed filenames do not abort a batch.
