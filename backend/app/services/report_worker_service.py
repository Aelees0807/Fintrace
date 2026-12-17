from datetime import date, datetime, timedelta, timezone
import logging
from typing import Any
from app.schemas.report import ReportGenerateSchema
from app.services.email_service import send_report_email
from app.services.report_scheduler import compute_next_scheduled_at, compute_reporting_period
from app.services.report_service import generate_report
from app.utils.supabase_rest import (
    SupabaseRestError,
    get_service_role_token,
    rest_get,
    rest_patch,
    rest_post,
)

logger = logging.getLogger("fintrace.reports.worker")

MAX_EMAIL_RETRIES = 5


def _deliver_for_log_row(
    service_token: str,
    *,
    log_row: dict[str, Any],
    recipient_email: str,
    report_type: str,
    export_format: str,
    period_start: date,
    period_end: date,
) -> dict[str, Any]:
    user_ctx = {"id": log_row["user_id"], "access_token": service_token}
    gen_schema = ReportGenerateSchema(
        report_type=report_type,
        export_format=export_format,
        period_preset="custom",
        start_date=period_start,
        end_date=period_end,
    )
    generated = generate_report(user_ctx, gen_schema, return_bytes=True)
    report_rec = generated["report"]
    dataset = generated["_dataset"]
    file_bytes = generated["_bytes"]

    rest_patch(
        "report_logs",
        service_token,
        params={"id": f"eq.{log_row['id']}"},
        json_body={
            "status": "generated",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "generated_report_id": report_rec["id"],
        },
    )

    delivery = send_report_email(
        recipient_email=recipient_email,
        recipient_name=dataset["user"]["name"],
        report_title=dataset["report_title"],
        period_start=dataset["period_start"],
        period_end=dataset["period_end"],
        summary=dataset["summary"],
        currency=dataset["user"]["currency"],
        report_id=report_rec["id"],
        file_name=report_rec["file_name"],
        file_bytes=file_bytes,
        mime_type=report_rec["mime_type"],
    )
    return {"report_rec": report_rec, "delivery": delivery}


def process_due_scheduled_reports(*, now_utc: datetime | None = None) -> dict[str, int]:
    """
    Process due automated email report schedules and retry failed deliveries.
    Safe under concurrent workers via UNIQUE idempotency_key in public.report_logs.
    """
    service_token = get_service_role_token()
    current_utc = now_utc or datetime.now(timezone.utc)
    if current_utc.tzinfo is None:
        current_utc = current_utc.replace(tzinfo=timezone.utc)

    stats = {
        "schedules_scanned": 0,
        "sent_count": 0,
        "retried_sent_count": 0,
        "failed_count": 0,
        "skipped_duplicates": 0,
    }

    # 1. Retry eligible failed report deliveries
    due_retries, _ = rest_get(
        "report_logs",
        service_token,
        params=[
            ("select", "*"),
            ("status", "eq.failed"),
            ("retry_count", f"lt.{MAX_EMAIL_RETRIES}"),
            ("next_retry_at", f"lte.{current_utc.isoformat()}"),
            ("order", "created_at.asc"),
        ],
    )
    for log_row in due_retries:
        if not log_row.get("report_preference_id"):
            continue
        pref_rows, _ = rest_get(
            "report_preferences",
            service_token,
            params=[("id", f"eq.{log_row['report_preference_id']}"), ("select", "*")],
        )
        if not pref_rows or not pref_rows[0].get("enabled"):
            continue

        rtype = log_row.get("report_type") or "complete"
        if rtype in ("weekly", "monthly", "yearly"):
            rtype = pref_rows[0].get("report_type") or "complete"
        try:
            res = _deliver_for_log_row(
                service_token,
                log_row=log_row,
                recipient_email=log_row["recipient_email"],
                report_type=rtype,
                export_format=log_row.get("report_format") or "pdf",
                period_start=date.fromisoformat(str(log_row["period_start"])),
                period_end=date.fromisoformat(str(log_row["period_end"])),
            )
            sent_ts = current_utc.isoformat()
            rest_patch(
                "report_logs",
                service_token,
                params={"id": f"eq.{log_row['id']}"},
                json_body={
                    "status": "sent",
                    "sent_at": sent_ts,
                    "email_provider_message_id": res["delivery"].get("message_id"),
                    "error_message": None,
                    "next_retry_at": None,
                },
            )
            rest_patch(
                "report_preferences",
                service_token,
                params={"id": f"eq.{pref_rows[0]['id']}"},
                json_body={"last_run_at": sent_ts},
            )
            stats["retried_sent_count"] += 1
        except Exception as exc:
            stats["failed_count"] += 1
            next_retry = int(log_row.get("retry_count") or 0) + 1
            backoff_min = min(60, 2 ** min(next_retry, 6))
            rest_patch(
                "report_logs",
                service_token,
                params={"id": f"eq.{log_row['id']}"},
                json_body={
                    "status": "failed",
                    "retry_count": next_retry,
                    "error_message": str(exc)[:500],
                    "next_retry_at": (
                        (current_utc + timedelta(minutes=backoff_min)).isoformat()
                        if next_retry < MAX_EMAIL_RETRIES
                        else None
                    ),
                },
            )

    # 2. Scan enabled report schedules whose next_run_at <= current_utc
    due_schedules, _ = rest_get(
        "report_preferences",
        service_token,
        params=[
            ("select", "*"),
            ("enabled", "eq.true"),
            ("next_run_at", "not.is.null"),
            ("next_run_at", f"lte.{current_utc.isoformat()}"),
            ("order", "next_run_at.asc"),
        ],
    )
    stats["schedules_scanned"] = len(due_schedules)

    for sched in due_schedules:
        sched_for_str = str(sched["next_run_at"])
        sched_for_dt = datetime.fromisoformat(sched_for_str.replace("Z", "+00:00"))
        tz_name = sched.get("timezone") or "Asia/Kolkata"
        freq = sched["frequency"]
        report_type = sched.get("report_type") or "complete"
        export_format = sched.get("report_format") or "pdf"
        coverage = sched.get("coverage_period") or "previous_period"
        idempotency_key = f"report-sched:{sched['id']}:{sched_for_dt.isoformat()}"

        p_start, p_end = compute_reporting_period(
            frequency=freq,
            coverage_period=coverage,
            scheduled_utc=sched_for_dt,
            tz_name=tz_name,
        )

        # Claim slot via UNIQUE idempotency_key before generating or sending
        try:
            log_row = rest_post(
                "report_logs",
                service_token,
                json_body={
                    "user_id": sched["user_id"],
                    "report_preference_id": sched["id"],
                    "report_type": report_type,
                    "frequency": freq,
                    "report_format": export_format,
                    "period_start": p_start.isoformat(),
                    "period_end": p_end.isoformat(),
                    "scheduled_for": sched_for_dt.isoformat(),
                    "status": "pending",
                    "recipient_email": sched["recipient_email"],
                    "idempotency_key": idempotency_key,
                    "retry_count": 0,
                },
            )[0]
        except SupabaseRestError as exc:
            if exc.status_code == 409:
                stats["skipped_duplicates"] += 1
                continue
            raise

        next_utc = compute_next_scheduled_at(
            frequency=freq,
            weekday=sched.get("weekday") or (sched.get("delivery_day") if freq == "weekly" else None),
            day_of_month=sched.get("day_of_month") or (sched.get("delivery_day") if freq in ("monthly", "yearly") else None),
            month_of_year=sched.get("month_of_year"),
            delivery_time=str(sched.get("delivery_time") or "09:00:00"),
            tz_name=tz_name,
            after_utc=max(sched_for_dt, current_utc),
        )

        try:
            res = _deliver_for_log_row(
                service_token,
                log_row=log_row,
                recipient_email=sched["recipient_email"],
                report_type=report_type,
                export_format=export_format,
                period_start=p_start,
                period_end=p_end,
            )
            sent_ts = current_utc.isoformat()
            rest_patch(
                "report_logs",
                service_token,
                params={"id": f"eq.{log_row['id']}"},
                json_body={
                    "status": "sent",
                    "sent_at": sent_ts,
                    "email_provider_message_id": res["delivery"].get("message_id"),
                    "error_message": None,
                },
            )
            rest_patch(
                "report_preferences",
                service_token,
                params={"id": f"eq.{sched['id']}"},
                json_body={
                    "last_run_at": sent_ts,
                    "next_run_at": next_utc.isoformat(),
                },
            )
            from app.services.notification_service import dispatch_notification_safe

            dispatch_notification_safe(
                {"id": sched["user_id"], "access_token": service_token},
                category="reports",
                priority="success",
                event_type="report.scheduled_sent",
                title=f"Scheduled {report_type.title()} Report Sent",
                message=f"Your scheduled {export_format.upper()} financial report for {p_start.isoformat()} to {p_end.isoformat()} was delivered to {sched['recipient_email']}.",
                related_entity_type="report",
                related_entity_id=res["report_rec"]["id"],
                action_url="/reports",
                idempotency_key=f"report-sent:{log_row['id']}",
                now_utc=current_utc,
            )
            stats["sent_count"] += 1
        except Exception as exc:
            stats["failed_count"] += 1
            logger.error("Scheduled report delivery failed pref=%s: %s", sched["id"], type(exc).__name__)
            rest_patch(
                "report_logs",
                service_token,
                params={"id": f"eq.{log_row['id']}"},
                json_body={
                    "status": "failed",
                    "retry_count": 1,
                    "error_message": str(exc)[:500],
                    "next_retry_at": (current_utc + timedelta(minutes=2)).isoformat(),
                },
            )
            from app.services.notification_service import dispatch_notification_safe

            dispatch_notification_safe(
                {"id": sched["user_id"], "access_token": service_token},
                category="reports",
                priority="warning",
                event_type="report.delivery_failed",
                title=f"Scheduled {report_type.title()} Report Delivery Failed",
                message=f"Scheduled report delivery to {sched['recipient_email']} encountered an error and will retry automatically.",
                action_url="/reports?tab=history",
                idempotency_key=f"report-fail:{log_row['id']}",
                send_email=True,
                now_utc=current_utc,
            )
            # Advance next_run_at cleanly so future cycles don't stack on top of this failed occurrence retry
            rest_patch(
                "report_preferences",
                service_token,
                params={"id": f"eq.{sched['id']}"},
                json_body={"next_run_at": next_utc.isoformat()},
            )

    logger.info("Scheduled report worker pass completed: %s", stats)
    return stats
