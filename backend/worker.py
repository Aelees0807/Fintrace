import argparse
import logging
import sys
import time
from app import create_app
from app.services.recurring_worker_service import process_due_recurring_schedules

logger = logging.getLogger("fintrace.worker.cli")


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
            stats = process_due_recurring_schedules()
            logger.info("Worker pass summary: %s", stats)
            return 0

        logger.info("Starting Fintrace recurring worker loop (interval=%ss)...", args.interval)
        while True:
            try:
                stats = process_due_recurring_schedules()
                logger.info("Worker pass summary: %s", stats)
            except KeyboardInterrupt:
                logger.info("Worker stopped by user.")
                return 0
            except Exception as exc:
                logger.exception("Unhandled error in worker pass: %s", exc)
            time.sleep(max(10, args.interval))


if __name__ == "__main__":
    sys.exit(main())
