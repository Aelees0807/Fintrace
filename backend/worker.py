import argparse
import logging
import sys
import time
from app import create_app
from app.services.notification_worker_service import process_notification_deliveries_and_cleanup
from app.services.recurring_worker_service import process_due_recurring_schedules
from app.services.report_worker_service import process_due_scheduled_reports

logger = logging.getLogger("fintrace.worker.cli")


def run_worker_pass() -> dict:
    recurring_stats = process_due_recurring_schedules()
    report_stats = process_due_scheduled_reports()
    notification_stats = process_notification_deliveries_and_cleanup()
    return {"recurring": recurring_stats, "reports": report_stats, "notifications": notification_stats}


def main() -> int:
    parser = argparse.ArgumentParser(description="Fintrace Recurring Transactions Automation Worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single processing pass and exit (recommended for Cron / Task Scheduler).",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=60,
        help="Polling interval in seconds when running continuously (default: 60).",
    )
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        if args.once:
            stats = run_worker_pass()
            logger.info("Worker pass summary: %s", stats)
            return 0

        logger.info("Starting Fintrace automation worker loop (interval=%ss)...", args.interval)
        while True:
            try:
                stats = run_worker_pass()
                logger.info("Worker pass summary: %s", stats)
            except KeyboardInterrupt:
                logger.info("Worker stopped by user.")
                return 0
            except Exception as exc:
                logger.exception("Unhandled error in worker pass: %s", exc)
            time.sleep(max(10, args.interval))


if __name__ == "__main__":
    sys.exit(main())
