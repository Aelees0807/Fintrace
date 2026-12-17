from datetime import date, datetime, timedelta, timezone
import logging
from typing import Any
from app.services.budget_service import sync_budget_alerts_safe
from app.services.recurrence_scheduler import compute_next_due_and_status
from app.services.recurring_service import (
    _build_reminder_copy,
    _today_in_tz,
)
from app.utils.supabase_rest import (
    SupabaseRestError,
    get_service_role_token,
    rest_get,
    rest_patch,
    rest_post,
    rest_rpc,
)

logger = logging.getLogger("fintrace.recurring.worker")

MAX_RETRY_ATTEMPTS = 5


def _record_occurrence_failure(
    service_token: str,
    *,
    schedule_id: str,
    user_id: str,
    scheduled_date: str,
    error_message: str,
    existing_occ: dict[str, Any] | None = None,
    now_utc: datetime | None = None,
) -> None:
    ref_utc = now_utc or datetime.now(timezone.utc)
    prev_attempts = int(existing_occ.get("attempt_count") or 0) if existing_occ else 0
    next_attempt = prev_attempts + 1
    backoff_minutes = min(60, 2 ** min(next_attempt, 6))
    next_retry_at = (
        (ref_utc + timedelta(minutes=backoff_minutes)).isoformat()
        if next_attempt < MAX_RETRY_ATTEMPTS
        else None
    )
    cleaned_err = (error_message or "Unknown worker processing error.")[:500]

    if existing_occ:
        rest_patch(
            "recurring_occurrences",
            service_token,
            params={"id": f"eq.{existing_occ['id']}"},
            json_body={
                "status": "failed",
                "attempt_count": next_attempt,
                "error_message": cleaned_err,
                "next_retry_at": next_retry_at,
            },
        )
    else:
        try:
            rest_post(
                "recurring_occurrences",
                service_token,
                json_body={
                    "recurring_transaction_id": schedule_id,
                    "user_id": user_id,
                    "scheduled_date": scheduled_date,
                    "status": "failed",
                    "attempt_count": next_attempt,
                    "error_message": cleaned_err,
                    "next_retry_at": next_retry_at,
                },
            )
        except SupabaseRestError as exc:
            if exc.status_code != 409:
                raise


def process_due_recurring_schedules(
    *,
    max_catchup_per_schedule: int = 31,
    now_utc: datetime | None = None,
) -> dict[str, int]:
    """
    Process due recurring schedules and retryable failed occurrences outside Flask HTTP requests.
    Designed to be idempotent under concurrent worker runs via PostgreSQL row locking and
    UNIQUE (recurring_transaction_id, scheduled_date).
    """
    service_token = get_service_role_token()
    current_utc = now_utc or datetime.now(timezone.utc)

    stats = {
        "schedules_scanned": 0,
        "generated_count": 0,
        "pending_manual_count": 0,
        "retried_success_count": 0,
        "failed_count": 0,
        "reminders_created": 0,
        "completed_count": 0,
    }
    affected_users: set[str] = set()

    # 1. Retry eligible failed occurrences
    due_retries, _ = rest_get(
        "recurring_occurrences",
        service_token,
        params=[
            ("select", "id,recurring_transaction_id,user_id,scheduled_date,attempt_count,next_retry_at"),
            ("status", "eq.failed"),
            ("attempt_count", f"lt.{MAX_RETRY_ATTEMPTS}"),
            ("next_retry_at", f"lte.{current_utc.isoformat()}"),
            ("order", "scheduled_date.asc"),
        ],
    )
    for failed_occ in due_retries:
        sched_rows, _ = rest_get(
            "recurring_transactions",
            service_token,
            params=[("id", f"eq.{failed_occ['recurring_transaction_id']}"), ("select", "*")],
        )
        if not sched_rows or sched_rows[0]["status"] != "active":
            continue
        sched = sched_rows[0]
        sched_d = date.fromisoformat(str(failed_occ["scheduled_date"]))
        end_d = date.fromisoformat(str(sched["end_date"])) if sched.get("end_date") else None
        next_due_d, next_status = compute_next_due_and_status(
            start_date=date.fromisoformat(str(sched["start_date"])),
            current_due_date=sched_d,
            end_date=end_d,
            frequency=sched["recurrence_frequency"],
            interval=int(sched.get("recurrence_interval") or 1),
            unit=sched.get("recurrence_unit") or "months",
        )
        try:
            rpc_rows = rest_rpc(
                "execute_recurring_occurrence",
                service_token,
                params={
                    "p_recurring_id": sched["id"],
                    "p_scheduled_date": sched_d.isoformat(),
                    "p_next_due_date": next_due_d.isoformat() if next_due_d else None,
                    "p_next_status": next_status,
                },
            )
            if rpc_rows and rpc_rows[0].get("created"):
                stats["retried_success_count"] += 1
                affected_users.add(sched["user_id"])
        except Exception as exc:
            stats["failed_count"] += 1
            _record_occurrence_failure(
                service_token,
                schedule_id=sched["id"],
                user_id=sched["user_id"],
                scheduled_date=sched_d.isoformat(),
                error_message=str(exc),
                existing_occ=failed_occ,
                now_utc=current_utc,
            )

    # 2. Scan active recurring schedules
    active_schedules, _ = rest_get(
        "recurring_transactions",
        service_token,
        params=[
            ("select", "*"),
            ("status", "eq.active"),
            ("next_due_date", "not.is.null"),
            ("order", "next_due_date.asc"),
        ],
    )
    stats["schedules_scanned"] = len(active_schedules)

    for sched in active_schedules:
        today_local = _today_in_tz(sched.get("timezone"))
        start_d = date.fromisoformat(str(sched["start_date"]))
        end_d = date.fromisoformat(str(sched["end_date"])) if sched.get("end_date") else None
        cur_due: date | None = date.fromisoformat(str(sched["next_due_date"]))

        # Complete schedule cleanly if next_due_date is already past end_date
        if end_d is not None and cur_due > end_d:
            rest_patch(
                "recurring_transactions",
                service_token,
                params={"id": f"eq.{sched['id']}"},
                json_body={"status": "completed", "next_due_date": None},
            )
            stats["completed_count"] += 1
            continue

        # Process due occurrences
        if sched.get("generation_mode") == "manual":
            if cur_due <= today_local:
                existing_occ, _ = rest_get(
                    "recurring_occurrences",
                    service_token,
                    params=[
                        ("recurring_transaction_id", f"eq.{sched['id']}"),
                        ("scheduled_date", f"eq.{cur_due.isoformat()}"),
                        ("select", "id,status"),
                    ],
                )
                if not existing_occ:
                    try:
                        rest_post(
                            "recurring_occurrences",
                            service_token,
                            json_body={
                                "recurring_transaction_id": sched["id"],
                                "user_id": sched["user_id"],
                                "scheduled_date": cur_due.isoformat(),
                                "status": "pending",
                            },
                        )
                        stats["pending_manual_count"] += 1
                    except SupabaseRestError as exc:
                        if exc.status_code != 409:
                            raise
        else:
            steps = 0
            while cur_due is not None and cur_due <= today_local and steps < max_catchup_per_schedule:
                steps += 1
                next_due_d, next_status = compute_next_due_and_status(
                    start_date=start_d,
                    current_due_date=cur_due,
                    end_date=end_d,
                    frequency=sched["recurrence_frequency"],
                    interval=int(sched.get("recurrence_interval") or 1),
                    unit=sched.get("recurrence_unit") or "months",
                )
                try:
                    rpc_rows = rest_rpc(
                        "execute_recurring_occurrence",
                        service_token,
                        params={
                            "p_recurring_id": sched["id"],
                            "p_scheduled_date": cur_due.isoformat(),
                            "p_next_due_date": next_due_d.isoformat() if next_due_d else None,
                            "p_next_status": next_status,
                        },
                    )
                    res = rpc_rows[0] if rpc_rows else {"created": False}
                    if not res.get("created"):
                        # Already processed by another worker or request -> safely advance loop guard
                        break
                    stats["generated_count"] += 1
                    affected_users.add(sched["user_id"])
                    from app.services.notification_service import dispatch_notification_safe

                    dispatch_notification_safe(
                        {"id": sched["user_id"], "access_token": service_token},
                        category="transactions",
                        priority="success",
                        event_type="recurring.occurrence_generated",
                        title=f"Recurring {sched['title']} Generated",
                        message=f"Your recurring {sched['title']} transaction was generated successfully for {cur_due.isoformat()}.",
                        related_entity_type="recurring_transaction",
                        related_entity_id=sched["id"],
                        action_url="/recurring",
                        idempotency_key=f"rec-gen:{sched['id']}:{cur_due.isoformat()}",
                        now_utc=current_utc,
                    )
                    if next_status == "completed":
                        stats["completed_count"] += 1
                        break
                    cur_due = next_due_d
                except Exception as exc:
                    stats["failed_count"] += 1
                    logger.error(
                        "Failed generating occurrence schedule=%s date=%s: %s",
                        sched["id"],
                        cur_due.isoformat(),
                        str(exc),
                    )
                    _record_occurrence_failure(
                        service_token,
                        schedule_id=sched["id"],
                        user_id=sched["user_id"],
                        scheduled_date=cur_due.isoformat(),
                        error_message=str(exc),
                        now_utc=current_utc,
                    )
                    from app.services.notification_service import dispatch_notification_safe

                    dispatch_notification_safe(
                        {"id": sched["user_id"], "access_token": service_token},
                        category="reminders",
                        priority="critical",
                        event_type="recurring.generation_failed",
                        title=f"Recurring Generation Failed: {sched['title']}",
                        message=f"Automatic generation for {sched['title']} on {cur_due.isoformat()} failed and will retry automatically.",
                        related_entity_type="recurring_transaction",
                        related_entity_id=sched["id"],
                        action_url="/recurring",
                        idempotency_key=f"rec-fail:{sched['id']}:{cur_due.isoformat()}",
                        send_email=True,
                        now_utc=current_utc,
                    )
                    break

        # 3. Sync reminders for active schedules across user & schedule reminder timings
        if cur_due is not None:
            from app.services.notification_service import dispatch_notification_safe, resolve_user_tz

            pref_rows, _ = rest_get(
                "notification_preferences",
                service_token,
                params=[
                    ("user_id", f"eq.{sched['user_id']}"),
                    ("select", "recurring_reminders_enabled,recurring_reminders,reminder_days_before,timezone"),
                ],
            )
            pref_row = pref_rows[0] if pref_rows else {}
            enabled = bool(pref_row.get("recurring_reminders", pref_row.get("recurring_reminders_enabled", True)))
            user_tz = pref_row.get("timezone") or sched.get("timezone") or "Asia/Kolkata"
            user_today_local = (
                current_utc.astimezone(resolve_user_tz(user_tz)).date()
                if now_utc is not None
                else _today_in_tz(user_tz)
            )

            candidate_days: list[int] = []
            if sched.get("reminder_days_before") is not None:
                candidate_days.append(int(sched["reminder_days_before"]))
            else:
                for d in pref_row.get("reminder_days_before") or []:
                    if int(d) in (0, 1, 3, 7) and int(d) not in candidate_days:
                        candidate_days.append(int(d))

            if enabled:
                for days_before in candidate_days:
                    trigger_start = cur_due - timedelta(days=days_before)
                    if trigger_start <= user_today_local <= cur_due:
                        existing_rem, _ = rest_get(
                            "recurring_reminders",
                            service_token,
                            params=[
                                ("recurring_transaction_id", f"eq.{sched['id']}"),
                                ("scheduled_date", f"eq.{cur_due.isoformat()}"),
                                ("days_before", f"eq.{days_before}"),
                                ("select", "id"),
                            ],
                        )
                        title, msg = _build_reminder_copy(sched, cur_due, days_before)
                        if not existing_rem:
                            try:
                                rest_post(
                                    "recurring_reminders",
                                    service_token,
                                    json_body={
                                        "user_id": sched["user_id"],
                                        "recurring_transaction_id": sched["id"],
                                        "scheduled_date": cur_due.isoformat(),
                                        "days_before": days_before,
                                        "title": title,
                                        "message": msg,
                                    },
                                )
                                stats["reminders_created"] += 1
                            except SupabaseRestError as exc:
                                if exc.status_code != 409:
                                    raise

                        from app.services.notification_service import dispatch_notification_safe

                        priority = "warning" if days_before == 0 else "informational"
                        ev_type = (
                            "recurring.due_today"
                            if days_before == 0
                            else (
                                "recurring.upcoming_income"
                                if sched.get("transaction_type") == "income"
                                else "recurring.upcoming_payment"
                            )
                        )
                        dispatch_notification_safe(
                            {"id": sched["user_id"], "access_token": service_token},
                            category="reminders",
                            priority=priority,
                            event_type=ev_type,
                            title=title,
                            message=msg,
                            related_entity_type="recurring_transaction",
                            related_entity_id=sched["id"],
                            action_url="/recurring",
                            idempotency_key=f"recurring-rem:{sched['id']}:{cur_due.isoformat()}:{days_before}",
                            send_email=True,
                            now_utc=current_utc,
                        )

    # 4. Sync Phase 6 budget alerts for users who received new generated transactions
    for uid in affected_users:
        sync_budget_alerts_safe({"id": uid, "access_token": service_token})

    logger.info("Recurring worker pass completed: %s", stats)
    return stats
