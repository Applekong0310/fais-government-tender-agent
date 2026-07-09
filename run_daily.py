"""Runs the full daily pipeline end-to-end: monitor tenders, attempt
document downloads, match MOF codes, score opportunities, generate the
executive report, and send the Telegram notification - all via a single
call to generate_daily_report().

Every run is logged to logs/daily_run.log (appended, so history builds up
day over day) as well as the console, so a run triggered by Windows Task
Scheduler at 9am - with nobody watching the terminal - still leaves a
record of what happened.

A Telegram failure is already handled inside generate_daily_report() and
never raises, so the report always gets written regardless. If the pipeline
itself fails unexpectedly (e.g. a tender site is unreachable), the error is
logged with a full traceback and this script exits with a non-zero code
instead of crashing silently - Windows Task Scheduler is configured (see
scripts/setup_scheduled_task.ps1) to automatically retry a non-zero exit
5 minutes later, up to 3 attempts.

Separately from the daily digest's tender content, every run also sends a
short Telegram notice about the SCHEDULED TASK's own outcome - "SUCCESS" or
"FAILED" - via send_pipeline_status_notification(). This covers a gap the
digest can't: if the pipeline crashes before any report/digest is ever
built (e.g. a tender site is unreachable), nothing else would tell the
user their 9am job failed. Like every other Telegram send in this project,
a failure to send this notice is caught and logged, never crashes the run.

Usage:
    python run_daily.py

To schedule this automatically at 9am on Windows, see
scripts/setup_scheduled_task.ps1 or the "Scheduling the daily run" section
in README.md.
"""

import logging
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from fais_agent.notifier.service import send_pipeline_status_notification  # noqa: E402
from fais_agent.reporter.service import generate_daily_report  # noqa: E402

DEFAULT_LOG_PATH = PROJECT_ROOT / "logs" / "daily_run.log"


def _configure_logging(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    root_logger = logging.getLogger("fais_agent")
    root_logger.setLevel(logging.INFO)
    for handler in root_logger.handlers[:]:
        handler.close()
        root_logger.removeHandler(handler)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)


def main(log_path: Path = DEFAULT_LOG_PATH) -> int:
    _configure_logging(log_path)
    logger = logging.getLogger("fais_agent.run_daily")

    logger.info("=== Daily run starting ===")
    run_at = datetime.now()
    try:
        report_path = generate_daily_report()
    except Exception as exc:
        logger.exception("Daily pipeline run FAILED.")
        notification = send_pipeline_status_notification(
            success=False,
            run_at=run_at,
            detail=(
                f"Error: {exc}\n\n"
                "Check logs/daily_run.log for the full traceback. Windows Task "
                "Scheduler will automatically retry this task in 5 minutes "
                "(up to 3 attempts total)."
            ),
        )
        logger.info("Failure status notification: %s", notification)
        return 1

    logger.info("=== Daily run complete. Report: %s ===", report_path)
    notification = send_pipeline_status_notification(
        success=True,
        run_at=run_at,
        detail=(
            "The scheduled daily pipeline completed successfully - tenders "
            "scanned, opportunities scored, and today's Executive Report/"
            "Telegram digest were sent."
        ),
    )
    logger.info("Success status notification: %s", notification)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
