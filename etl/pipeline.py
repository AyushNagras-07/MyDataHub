import psycopg2
from etl.utils.retry import retry_operation
from etl.extract.daily_input import extract_daily_data
from etl.validation.daily_validation import validate_daily_data
from etl.transform.daily_transform import transform_daily_data
from etl.load.postgres_loader import load_daily_data
from etl.config.logging_config import setup_logging
from etl.utils.file_handler import move_file
import os
import time
import logging
from etl.load.pipeline_run_loader import (
    create_pipeline_run,
    complete_pipeline_run,
    record_pipeline_error
)
from etl.config.settings import (
    RAW_FOLDER,
    PROCESSED_FOLDER,
    FAILED_FOLDER,
    USER_ID,
    MAX_RETRY_ATTEMPTS,
    RETRY_DELAY
)
RETRYABLE_DB_ERRORS = (
    psycopg2.OperationalError,
    psycopg2.InterfaceError,
)

setup_logging()

logger = logging.getLogger(__name__)


def process_file(file_path,pipeline_run_id):

    logger.info("Processing file: %s", file_path)

    stage = "EXTRACT"

    try:
        data = extract_daily_data(file_path)
        logger.info("Extract completed")

        stage = "VALIDATION"

        valid, errors = validate_daily_data(data)

        if not valid:
            logger.error(
                "VALIDATION failed | file=%s | errors=%s",
                file_path,
                errors
            )
            record_pipeline_error(
                pipeline_run_id=pipeline_run_id,
                file_name=file_path.name,
                stage="VALIDATION",
                error_type="ValidationError",
                error_message="; ".join(errors)
            )
            return False

        logger.info("Validation passed")

        stage = "TRANSFORMATION"

        transformed_data = transform_daily_data(data)
        logger.info("Transformation completed")

        stage = "LOAD"

        def load_operation():
            load_daily_data(
                transformed_data,
                USER_ID
            )

        retry_operation(
            load_operation,
            max_attempts=MAX_RETRY_ATTEMPTS,
            delay=RETRY_DELAY,
            retry_exceptions=RETRYABLE_DB_ERRORS
        )

        logger.info("Load completed")

        return True

    except Exception as error:

        logger.exception(
            "%s failed | file=%s | reason=%s",
            stage,
            file_path,
            error
        )
        record_pipeline_error(
            pipeline_run_id=pipeline_run_id,
            file_name=file_path.name,
            stage=stage,
            error_type=type(error).__name__,
            error_message=str(error)
        )


        return False

def run_pipeline():
    start_time = time.time()

    json_files = []
    successful_files = []
    failed_files = []
    pipeline_run_id = None

    try:
        logger.info("Starting MyDataHub Batch ETL")

        pipeline_run_id = retry_operation(
            create_pipeline_run,
            max_attempts=5,
            delay=2,
            retry_exceptions=RETRYABLE_DB_ERRORS
        )

        logger.info(
            "Pipeline run created | run_id=%s",
            pipeline_run_id
        )

        json_files = sorted(
            RAW_FOLDER.glob("*.json")
        )

        logger.info(
            "Found %s JSON files",
            len(json_files)
        )

        for file_path in json_files:

            success = process_file(
                file_path,
                pipeline_run_id
            )

            if success:

                move_file(
                    file_path,
                    PROCESSED_FOLDER
                )

                successful_files.append(
                    file_path.name
                )

                logger.info(
                    "File moved to processed: %s",
                    file_path.name
                )

            else:

                move_file(
                    file_path,
                    FAILED_FOLDER
                )

                failed_files.append(
                    file_path.name
                )

                logger.info(
                    "File moved to failed: %s",
                    file_path.name
                )

        execution_time = time.time() - start_time

        total_files = len(json_files)
        successful_count = len(successful_files)
        failed_count = len(failed_files)

        if failed_count == 0:
            status = "SUCCESS"
        elif successful_count > 0:
            status = "PARTIAL_SUCCESS"
        else:
            status = "FAILED"

        success_rate = (
            (successful_count / total_files) * 100
            if total_files > 0
            else 0
        )

        logger.info("=" * 50)
        logger.info("BATCH PIPELINE SUMMARY")
        logger.info("=" * 50)
        logger.info("Total files: %s", total_files)
        logger.info("Successful files: %s", successful_count)
        logger.info("Failed files: %s", failed_count)
        logger.info("Success rate: %.2f%%", success_rate)
        logger.info("Execution time: %.2f seconds", execution_time)

        if failed_files:
            logger.info(
                "Failed files list: %s",
                failed_files
            )

        logger.info("=" * 50)

        complete_pipeline_run(
            pipeline_run_id=pipeline_run_id,
            total_files=total_files,
            successful_files=successful_count,
            failed_files=failed_count,
            execution_time=execution_time,
            status=status
        )

    except Exception as error:

        execution_time = time.time() - start_time

        logger.exception(
            "Pipeline failed | run_id=%s | reason=%s",
            pipeline_run_id,
            error
        )

        if pipeline_run_id is not None:

            try:
                complete_pipeline_run(
                    pipeline_run_id=pipeline_run_id,
                    total_files=len(json_files),
                    successful_files=len(successful_files),
                    failed_files=len(failed_files),
                    execution_time=execution_time,
                    status="FAILED"
                )

            except Exception as finalize_error:

                logger.exception(
                    "Failed to finalize pipeline run | run_id=%s | reason=%s",
                    pipeline_run_id,
                    finalize_error
                )

        raise

if __name__ == "__main__":
    from pathlib import Path
    from dotenv import load_dotenv

    load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")

    run_pipeline()