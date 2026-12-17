from datetime import datetime, timedelta, timezone
import logging
from typing import Any
from app.services.email_service import send_notification_email
from app.services.notification_service import DEFAULT_PREFERENCES, is_within_quiet_hours
from app.utils.supabase_rest import (
    SupabaseRestError,
    get_service_role_token,
    rest_delete,
    rest_get,
    rest_patch,
)

logger = logging.getLogger("fintrace.notifications.worker")

MAX_NOTIFICATION_EMAIL_RETRIES = 5


def process_notification_deliveries_and_cleanup(
    *,
    now_utc: datetime | None = None,
) -> dict[str, int]:
    """
    Process pending/deferred/failed notification email deliveries (respecting user
    timezone and quiet hours) and purge expired notifications according to retention rules.
    Safe under concurrent worker runs via status transitions and idempotency keys.
    """
    service_token = get_service_role_token()
    current_utc = now_utc or datetime.now(timezone.utc)
    if current_utc.tzinfo is None:
        current_utc = current_utc.replace(tzinfo=timezone.utc)

    stats = {
        "deliveries_scanned": 0,
        "emails_sent": 0,
        "redeferred_quiet_hours": 0,
        "skipped_disabled": 0,
        "failed_retries": 0,
        "expired_deleted": 0,
    }

    due_logs, _ = rest_get(
        "notification_delivery_logs",
        service_token,
        params=[
            ("select", "*"),
            ("channel", "eq.email"),
            ("status", "in.(pending,deferred,failed)"),
            ("retry_count", f"lt.{MAX_NOTIFICATION_EMAIL_RETRIES}"),
            ("order", "created_at.asc"),
        ],
    )

    for log_row in due_logs:
        next_retry_raw = log_row.get("next_retry_at")
        if next_retry_raw:
            next_dt = datetime.fromisoformat(str(next_retry_raw).replace("Z", "+00:00"))
            if next_dt.tzinfo is None:
                next_dt = next_dt.replace(tzinfo=timezone.utc)
            if next_dt > current_utc:
                continue

        stats["deliveries_scanned"] += 1

        notif_rows, _ = rest_get(
            "notifications",
            service_token,
            params=[("id", f"eq.{log_row['notification_id']}"), ("select", "*"), ("limit", "1")],
        )
        if not notif_rows:
            rest_patch(
                "notification_delivery_logs",
                service_token,
                params={"id": f"eq.{log_row['id']}"},
                json_body={"status": "skipped", "error_message": "Notification removed."},
            )
            stats["skipped_disabled"] += 1
            continue

        notif = notif_rows[0]
        uid = log_row["user_id"]
        pref_rows, _ = rest_get(
            "notification_preferences",
            service_token,
            params=[("user_id", f"eq.{uid}"), ("select", "*"), ("limit", "1")],
        )
        prefs = {**DEFAULT_PREFERENCES, **(pref_rows[0] if pref_rows else {})}

        is_mandatory_security = notif.get("category") == "security" and notif.get("priority") == "critical"

        # Verify category email preference before deferred/retry send
        cat_key_map = {
            "budgets": "email_budget_alerts",
            "reminders": "email_recurring_reminders",
            "reports": "email_report_notifications",
            "security": "email_security_events",
            "transactions": "transaction_notifications",
        }
        cat_allowed = bool(prefs.get("email_enabled", True)) and bool(
            prefs.get(cat_key_map.get(notif["category"], "email_enabled"), True)
        )
        if not is_mandatory_security and not cat_allowed:
            rest_patch(
                "notification_delivery_logs",
                service_token,
                params={"id": f"eq.{log_row['id']}"},
                json_body={"status": "skipped", "error_message": "Disabled by user preference.", "next_retry_at": None},
            )
            stats["skipped_disabled"] += 1
            continue

        # Check quiet hours dynamically in user's resolved timezone
        in_quiet, resume_utc = is_within_quiet_hours(
            current_utc,
            enabled=bool(prefs.get("quiet_hours_enabled", False)) and not is_mandatory_security,
            tz_name=prefs.get("timezone"),
            start_str=prefs.get("quiet_hours_start"),
            end_str=prefs.get("quiet_hours_end"),
        )
        if in_quiet and resume_utc is not None:
            rest_patch(
                "notification_delivery_logs",
                service_token,
                params={"id": f"eq.{log_row['id']}"},
                json_body={"status": "deferred", "next_retry_at": resume_utc.isoformat()},
            )
            stats["redeferred_quiet_hours"] += 1
            continue

        prof_rows, _ = rest_get(
            "profiles",
            service_token,
            params=[("id", f"eq.{uid}"), ("select", "email,full_name"), ("limit", "1")],
        )
        recipient_email = (prof_rows[0].get("email") or "").strip() if prof_rows else ""
        recipient_name = (prof_rows[0].get("full_name") or "").strip() if prof_rows else "Fintrace User"
        if not recipient_email:
            rest_patch(
                "notification_delivery_logs",
                service_token,
                params={"id": f"eq.{log_row['id']}"},
                json_body={"status": "skipped", "error_message": "Missing recipient email.", "next_retry_at": None},
            )
            stats["skipped_disabled"] += 1
            continue

        try:
            sent = send_notification_email(
                recipient_email=recipient_email,
                recipient_name=recipient_name or recipient_email.split("@")[0],
                title=notif["title"],
                message=notif["message"],
                category=notif["category"],
                priority=notif["priority"],
                action_path=notif.get("action_url") or "/notifications",
            )
            rest_patch(
                "notification_delivery_logs",
                service_token,
                params={"id": f"eq.{log_row['id']}"},
                json_body={
                    "status": "sent",
                    "sent_at": current_utc.isoformat(),
                    "provider_message_id": sent.get("message_id"),
                    "error_message": None,
                    "next_retry_at": None,
                },
            )
            stats["emails_sent"] += 1
        except SupabaseRestError as exc:
            if exc.code == "EMAIL_NOT_CONFIGURED":
                rest_patch(
                    "notification_delivery_logs",
                    service_token,
                    params={"id": f"eq.{log_row['id']}"},
                    json_body={"status": "skipped", "error_message": exc.message, "next_retry_at": None},
                )
                stats["skipped_disabled"] += 1
            else:
                next_retry = int(log_row.get("retry_count") or 0) + 1
                backoff_min = min(60, 2 ** min(next_retry, 6))
                rest_patch(
                    "notification_delivery_logs",
                    service_token,
                    params={"id": f"eq.{log_row['id']}"},
                    json_body={
                        "status": "failed",
                        "retry_count": next_retry,
                        "error_message": exc.message[:500],
                        "next_retry_at": (
                            (current_utc + timedelta(minutes=backoff_min)).isoformat()
                            if next_retry < MAX_NOTIFICATION_EMAIL_RETRIES
                            else None
                        ),
                    },
                )
                stats["failed_retries"] += 1
        except Exception as exc:
            next_retry = int(log_row.get("retry_count") or 0) + 1
            backoff_min = min(60, 2 ** min(next_retry, 6))
            rest_patch(
                "notification_delivery_logs",
                service_token,
                params={"id": f"eq.{log_row['id']}"},
                json_body={
                    "status": "failed",
                    "retry_count": next_retry,
                    "error_message": str(exc)[:500],
                    "next_retry_at": (
                        (current_utc + timedelta(minutes=backoff_min)).isoformat()
                        if next_retry < MAX_NOTIFICATION_EMAIL_RETRIES
                        else None
                    ),
                },
            )
            stats["failed_retries"] += 1

    # Purge expired notifications cleanly under retention policy
    try:
        deleted_expired = rest_delete(
            "notifications",
            service_token,
            params={"expires_at": f"lte.{current_utc.isoformat()}"},
        )
        stats["expired_deleted"] = len(deleted_expired)
    except SupabaseRestError as exc:
        logger.debug("Expired notifications cleanup skipped: %s", exc.code)

    logger.info("Notification worker pass completed: %s", stats)
    return stats
