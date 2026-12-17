from datetime import date, datetime, time, timedelta, timezone
import logging
import math
from typing import Any
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.schemas.notification import (
    NOTIFICATION_CATEGORIES,
    NOTIFICATION_PRIORITIES,
    NotificationPreferencesUpdateSchema,
)
from app.services.email_service import send_notification_email
from app.utils.supabase_rest import (
    SupabaseRestError,
    get_service_role_token,
    rest_delete,
    rest_get,
    rest_patch,
    rest_post,
)

logger = logging.getLogger("fintrace.notifications")

DEFAULT_PREFERENCES: dict[str, Any] = {
    "in_app_enabled": True,
    "email_enabled": True,
    "transaction_notifications": True,
    "budget_alerts": True,
    "recurring_reminders": True,
    "report_notifications": True,
    "security_notifications": True,
    "optional_activity_notifications": False,
    "email_budget_alerts": True,
    "email_recurring_reminders": True,
    "email_report_notifications": True,
    "email_security_events": True,
    "email_notifications": True,
    "budget_alerts_enabled": True,
    "recurring_reminders_enabled": True,
    "reminder_days_before": [0, 1, 3],
    "timezone": "Asia/Kolkata",
    "preferred_language": "en",
    "quiet_hours_enabled": False,
    "quiet_hours_start": "22:00:00",
    "quiet_hours_end": "07:00:00",
    "retention_days": 90,
}


def resolve_user_tz(tz_name: str | None) -> Any:
    cleaned = (tz_name or "Asia/Kolkata").strip() or "Asia/Kolkata"
    try:
        return ZoneInfo(cleaned)
    except ZoneInfoNotFoundError:
        try:
            return ZoneInfo("Asia/Kolkata")
        except ZoneInfoNotFoundError:
            return timezone(timedelta(hours=5, minutes=30))


def _parse_time_value(raw: Any, fallback: time) -> time:
    if isinstance(raw, time):
        return raw
    if not raw:
        return fallback
    text = str(raw).strip()
    try:
        return time.fromisoformat(text)
    except ValueError:
        return fallback


def is_within_quiet_hours(
    now_utc: datetime,
    *,
    enabled: bool,
    tz_name: str | None,
    start_str: str | None,
    end_str: str | None,
) -> tuple[bool, datetime | None]:
    """
    Determine whether now_utc falls inside user's quiet hours in their local timezone.
    Supports both same-day windows (e.g. 13:00-15:00) and overnight windows (22:00-07:00).
    Returns (in_quiet_hours, resume_utc_datetime_or_none).
    """
    if not enabled:
        return False, None

    tz = resolve_user_tz(tz_name)
    utc_dt = now_utc if now_utc.tzinfo else now_utc.replace(tzinfo=timezone.utc)
    local_dt = utc_dt.astimezone(tz)
    local_t = local_dt.time().replace(tzinfo=None)

    start_t = _parse_time_value(start_str, time(22, 0))
    end_t = _parse_time_value(end_str, time(7, 0))

    if start_t == end_t:
        return False, None

    if start_t < end_t:
        if start_t <= local_t < end_t:
            resume_local = datetime.combine(local_dt.date(), end_t, tzinfo=tz)
            return True, resume_local.astimezone(timezone.utc)
        return False, None

    # Overnight wrap-around (e.g., 22:00 -> 07:00)
    if local_t >= start_t:
        resume_date = local_dt.date() + timedelta(days=1)
        resume_local = datetime.combine(resume_date, end_t, tzinfo=tz)
        return True, resume_local.astimezone(timezone.utc)
    if local_t < end_t:
        resume_local = datetime.combine(local_dt.date(), end_t, tzinfo=tz)
        return True, resume_local.astimezone(timezone.utc)

    return False, None


def _validate_uuid(raw: str | None, field_name: str = "id") -> str:
    try:
        return str(uuid.UUID(str(raw).strip()))
    except (TypeError, ValueError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", f"Invalid {field_name} UUID.", 400) from exc


def _merge_preferences(row: dict[str, Any] | None) -> dict[str, Any]:
    merged = dict(DEFAULT_PREFERENCES)
    if row:
        for k, v in row.items():
            if v is not None:
                merged[k] = v

    # Sync legacy Phase 6/7 booleans seamlessly
    if row and "budget_alerts" not in row and "budget_alerts_enabled" in row:
        merged["budget_alerts"] = bool(row["budget_alerts_enabled"])
    if row and "recurring_reminders" not in row and "recurring_reminders_enabled" in row:
        merged["recurring_reminders"] = bool(row["recurring_reminders_enabled"])

    merged["budget_alerts_enabled"] = bool(merged["budget_alerts"])
    merged["recurring_reminders_enabled"] = bool(merged["recurring_reminders"])
    merged["email_notifications"] = bool(merged["email_enabled"])
    merged["mandatory_security_locked"] = True
    return merged


def get_notification_preferences(user_ctx: dict[str, Any]) -> dict[str, Any]:
    rows, _ = rest_get(
        "notification_preferences",
        user_ctx["access_token"],
        params=[("user_id", f"eq.{user_ctx['id']}"), ("select", "*"), ("limit", "1")],
    )
    return _merge_preferences(rows[0] if rows else None)


def update_notification_preferences(
    user_ctx: dict[str, Any],
    schema: NotificationPreferencesUpdateSchema,
) -> dict[str, Any]:
    updates = schema.model_dump(exclude_unset=True)
    if not updates:
        return get_notification_preferences(user_ctx)

    # Keep legacy columns synchronized
    db_payload = dict(updates)
    if "budget_alerts" in db_payload:
        db_payload["budget_alerts_enabled"] = bool(db_payload["budget_alerts"])
    if "recurring_reminders" in db_payload:
        db_payload["recurring_reminders_enabled"] = bool(db_payload["recurring_reminders"])
    if "email_enabled" in db_payload:
        db_payload["email_notifications"] = bool(db_payload["email_enabled"])

    existing, _ = rest_get(
        "notification_preferences",
        user_ctx["access_token"],
        params=[("user_id", f"eq.{user_ctx['id']}"), ("select", "id"), ("limit", "1")],
    )
    if existing:
        rows = rest_patch(
            "notification_preferences",
            user_ctx["access_token"],
            params={"user_id": f"eq.{user_ctx['id']}"},
            json_body=db_payload,
        )
    else:
        insert_body = {"user_id": user_ctx["id"], **db_payload}
        rows = rest_post(
            "notification_preferences",
            user_ctx["access_token"],
            json_body=insert_body,
        )

    # Also keep profiles.timezone synced when user changes preferred timezone
    if "timezone" in updates and updates["timezone"]:
        try:
            rest_patch(
                "profiles",
                user_ctx["access_token"],
                params={"id": f"eq.{user_ctx['id']}"},
                json_body={"timezone": updates["timezone"]},
            )
        except SupabaseRestError:
            pass

    return _merge_preferences(rows[0] if rows else None)


def _in_app_allowed(prefs: dict[str, Any], *, category: str, is_optional_activity: bool, force_security: bool) -> bool:
    if force_security and category == "security":
        return True
    if not prefs.get("in_app_enabled", True):
        return False
    if is_optional_activity and not prefs.get("optional_activity_notifications", False):
        return False
    key_map = {
        "transactions": "transaction_notifications",
        "budgets": "budget_alerts",
        "reminders": "recurring_reminders",
        "reports": "report_notifications",
        "security": "security_notifications",
    }
    return bool(prefs.get(key_map.get(category, "transaction_notifications"), True))


def _email_allowed(prefs: dict[str, Any], *, category: str, force_security: bool) -> bool:
    if force_security and category == "security":
        return True
    if not prefs.get("email_enabled", True):
        return False
    key_map = {
        "transactions": "transaction_notifications",
        "budgets": "email_budget_alerts",
        "reminders": "email_recurring_reminders",
        "reports": "email_report_notifications",
        "security": "email_security_events",
    }
    return bool(prefs.get(key_map.get(category, "email_enabled"), True))


def _resolve_profile_recipient(user_ctx: dict[str, Any]) -> tuple[str, str]:
    email = (user_ctx.get("email") or "").strip()
    name = (user_ctx.get("full_name") or "").strip()
    if email and name:
        return email, name
    try:
        rows, _ = rest_get(
            "profiles",
            user_ctx["access_token"],
            params=[("id", f"eq.{user_ctx['id']}"), ("select", "email,full_name"), ("limit", "1")],
        )
        if rows:
            email = (rows[0].get("email") or email).strip()
            name = (rows[0].get("full_name") or name).strip()
    except SupabaseRestError:
        pass
    return email, (name or (email.split("@")[0] if email else "Fintrace User"))


def _write_delivery_log(
    *,
    notification_id: str,
    user_id: str,
    channel: str,
    status: str,
    idempotency_key: str | None = None,
    provider_message_id: str | None = None,
    error_message: str | None = None,
    retry_count: int = 0,
    next_retry_at: datetime | None = None,
    sent_at: datetime | None = None,
) -> None:
    try:
        service_token = get_service_role_token()
    except SupabaseRestError:
        # In environments without service role key configured in Flask request tests, skip log insert gracefully
        return

    try:
        rest_post(
            "notification_delivery_logs",
            service_token,
            json_body={
                "notification_id": notification_id,
                "user_id": user_id,
                "channel": channel,
                "status": status,
                "provider_message_id": provider_message_id,
                "error_message": error_message[:500] if error_message else None,
                "retry_count": retry_count,
                "next_retry_at": next_retry_at.isoformat() if next_retry_at else None,
                "idempotency_key": idempotency_key,
                "sent_at": sent_at.isoformat() if sent_at else None,
            },
        )
    except SupabaseRestError as exc:
        if exc.status_code != 409:
            logger.debug("Delivery log insert skipped: %s", exc.code)


def dispatch_notification(
    user_ctx: dict[str, Any],
    *,
    category: str,
    title: str,
    message: str,
    priority: str = "informational",
    event_type: str | None = None,
    related_entity_type: str | None = None,
    related_entity_id: str | None = None,
    action_url: str | None = None,
    metadata: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
    is_optional_activity: bool = False,
    force_security: bool = False,
    send_email: bool = False,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """
    Centralized notification dispatcher across all Fintrace modules.
    Respects user in-app/email preferences, timezone, quiet hours, retention expiry,
    mandatory security event overrides, and DB idempotency deduplication.
    """
    if category not in NOTIFICATION_CATEGORIES:
        raise SupabaseRestError("VALIDATION_ERROR", f"Unsupported notification category '{category}'.", 400)
    if priority not in NOTIFICATION_PRIORITIES:
        raise SupabaseRestError("VALIDATION_ERROR", f"Unsupported notification priority '{priority}'.", 400)

    current_utc = now_utc or datetime.now(timezone.utc)
    if current_utc.tzinfo is None:
        current_utc = current_utc.replace(tzinfo=timezone.utc)

    prefs = get_notification_preferences(user_ctx)
    create_in_app = _in_app_allowed(
        prefs,
        category=category,
        is_optional_activity=is_optional_activity,
        force_security=force_security,
    )
    want_email = bool(send_email) and _email_allowed(
        prefs,
        category=category,
        force_security=force_security,
    )

    if not create_in_app and not want_email:
        return {"created": False, "skipped_reason": "disabled_by_preferences", "email_status": "skipped"}

    retention_days = int(prefs.get("retention_days") or 90)
    expires_at = current_utc + timedelta(days=retention_days)

    notif_payload = {
        "user_id": user_ctx["id"],
        "title": str(title).strip()[:160],
        "message": str(message).strip()[:1000],
        "category": category,
        "priority": priority,
        "event_type": event_type,
        "related_entity_type": related_entity_type,
        "related_entity_id": related_entity_id,
        "action_url": action_url,
        "metadata_json": metadata or {},
        "idempotency_key": idempotency_key,
        "is_read": False,
        "expires_at": expires_at.isoformat(),
    }

    try:
        inserted = rest_post("notifications", user_ctx["access_token"], json_body=notif_payload)
    except SupabaseRestError as exc:
        if exc.status_code == 409 and idempotency_key:
            return {"created": False, "duplicate": True, "email_status": "skipped"}
        raise

    notif_row = inserted[0]
    if create_in_app:
        _write_delivery_log(
            notification_id=notif_row["id"],
            user_id=user_ctx["id"],
            channel="in_app",
            status="sent",
            idempotency_key=f"in_app:{notif_row['id']}",
            sent_at=current_utc,
        )

    email_status = "not_requested"
    if want_email:
        in_quiet, resume_utc = is_within_quiet_hours(
            current_utc,
            enabled=bool(prefs.get("quiet_hours_enabled", False)) and not force_security,
            tz_name=prefs.get("timezone"),
            start_str=prefs.get("quiet_hours_start"),
            end_str=prefs.get("quiet_hours_end"),
        )
        email_idem = f"email:{notif_row['id']}"
        if in_quiet and resume_utc is not None:
            email_status = "deferred"
            _write_delivery_log(
                notification_id=notif_row["id"],
                user_id=user_ctx["id"],
                channel="email",
                status="deferred",
                idempotency_key=email_idem,
                next_retry_at=resume_utc,
            )
        else:
            recipient_email, recipient_name = _resolve_profile_recipient(user_ctx)
            if not recipient_email:
                email_status = "skipped"
                _write_delivery_log(
                    notification_id=notif_row["id"],
                    user_id=user_ctx["id"],
                    channel="email",
                    status="skipped",
                    idempotency_key=email_idem,
                    error_message="Recipient email unavailable.",
                )
            else:
                try:
                    sent = send_notification_email(
                        recipient_email=recipient_email,
                        recipient_name=recipient_name,
                        title=notif_row["title"],
                        message=notif_row["message"],
                        category=category,
                        priority=priority,
                        action_path=action_url or "/notifications",
                    )
                    email_status = "sent"
                    _write_delivery_log(
                        notification_id=notif_row["id"],
                        user_id=user_ctx["id"],
                        channel="email",
                        status="sent",
                        idempotency_key=email_idem,
                        provider_message_id=sent.get("message_id"),
                        sent_at=current_utc,
                    )
                except SupabaseRestError as exc:
                    if exc.code == "EMAIL_NOT_CONFIGURED":
                        email_status = "skipped"
                        _write_delivery_log(
                            notification_id=notif_row["id"],
                            user_id=user_ctx["id"],
                            channel="email",
                            status="skipped",
                            idempotency_key=email_idem,
                            error_message=exc.message,
                        )
                    else:
                        email_status = "failed"
                        _write_delivery_log(
                            notification_id=notif_row["id"],
                            user_id=user_ctx["id"],
                            channel="email",
                            status="failed",
                            idempotency_key=email_idem,
                            error_message=exc.message,
                            retry_count=1,
                            next_retry_at=current_utc + timedelta(minutes=2),
                        )

    return {"created": True, "notification": notif_row, "email_status": email_status}


def dispatch_notification_safe(user_ctx: dict[str, Any], **kwargs) -> dict[str, Any] | None:
    """Safe wrapper ensuring primary user mutations do not fail if optional notification logging errors."""
    try:
        return dispatch_notification(user_ctx, **kwargs)
    except Exception as exc:
        logger.debug("Notification dispatch skipped/failed safely: %s", type(exc).__name__)
        return None


def list_notifications(user_ctx: dict[str, Any], query: dict[str, str]) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        page = max(1, int(query.get("page", 1)))
        per_page = int(query.get("per_page", 20))
    except (TypeError, ValueError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", "Pagination parameters must be integers.", 400) from exc

    if per_page < 1 or per_page > 100:
        raise SupabaseRestError("VALIDATION_ERROR", "per_page must be between 1 and 100.", 400)

    category = (query.get("category") or "all").strip().lower()
    if category != "all" and category not in NOTIFICATION_CATEGORIES:
        raise SupabaseRestError("VALIDATION_ERROR", "Invalid notification category filter.", 400)

    status = (query.get("status") or "all").strip().lower()
    if status not in ("all", "unread", "read"):
        raise SupabaseRestError("VALIDATION_ERROR", "status filter must be all, unread, or read.", 400)

    priority = (query.get("priority") or "").strip().lower()
    if priority and priority not in NOTIFICATION_PRIORITIES:
        raise SupabaseRestError("VALIDATION_ERROR", "Invalid priority filter.", 400)

    now_iso = datetime.now(timezone.utc).isoformat()
    params: list[tuple[str, str]] = [
        ("select", "*"),
        ("user_id", f"eq.{user_ctx['id']}"),
        ("or", f"(expires_at.is.null,expires_at.gt.{now_iso})"),
        ("order", "is_read.asc,created_at.desc"),
    ]
    if category != "all":
        params.append(("category", f"eq.{category}"))
    if status == "unread":
        params.append(("is_read", "eq.false"))
    elif status == "read":
        params.append(("is_read", "eq.true"))
    if priority:
        params.append(("priority", f"eq.{priority}"))

    offset = (page - 1) * per_page
    rows, total = rest_get(
        "notifications",
        user_ctx["access_token"],
        params=params,
        range_header=f"{offset}-{offset + per_page - 1}",
        count_exact=True,
    )

    _, unread_total = rest_get(
        "notifications",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("is_read", "eq.false"),
            ("or", f"(expires_at.is.null,expires_at.gt.{now_iso})"),
            ("select", "id"),
        ],
        range_header="0-0",
        count_exact=True,
    )

    total_count = total if total is not None else len(rows)
    total_pages = max(1, math.ceil(total_count / per_page)) if total_count > 0 else 1

    return (
        {
            "notifications": rows,
            "unread_count": int(unread_total or 0),
        },
        {
            "page": page,
            "per_page": per_page,
            "total": total_count,
            "total_pages": total_pages,
        },
    )


def get_unread_count(user_ctx: dict[str, Any]) -> dict[str, int]:
    now_iso = datetime.now(timezone.utc).isoformat()
    rows, total = rest_get(
        "notifications",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("is_read", "eq.false"),
            ("or", f"(expires_at.is.null,expires_at.gt.{now_iso})"),
            ("select", "id"),
        ],
        range_header="0-0",
        count_exact=True,
    )
    return {"unread_count": int(total if total is not None else len(rows))}


def mark_notification_read(user_ctx: dict[str, Any], notification_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid(notification_id, "notification_id")
    patched = rest_patch(
        "notifications",
        user_ctx["access_token"],
        params={"id": f"eq.{valid_id}", "user_id": f"eq.{user_ctx['id']}"},
        json_body={
            "is_read": True,
            "read_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    if not patched:
        raise SupabaseRestError("NOT_FOUND", "Notification not found.", 404)
    return patched[0]


def mark_all_notifications_read(user_ctx: dict[str, Any]) -> dict[str, Any]:
    patched = rest_patch(
        "notifications",
        user_ctx["access_token"],
        params={"user_id": f"eq.{user_ctx['id']}", "is_read": "eq.false"},
        json_body={
            "is_read": True,
            "read_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return {"marked_read_count": len(patched)}


def delete_notification(user_ctx: dict[str, Any], notification_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid(notification_id, "notification_id")
    deleted = rest_delete(
        "notifications",
        user_ctx["access_token"],
        params={"id": f"eq.{valid_id}", "user_id": f"eq.{user_ctx['id']}"},
    )
    if not deleted:
        raise SupabaseRestError("NOT_FOUND", "Notification not found.", 404)
    return {"deleted_id": valid_id}


def clear_read_notifications(user_ctx: dict[str, Any]) -> dict[str, Any]:
    deleted = rest_delete(
        "notifications",
        user_ctx["access_token"],
        params={"user_id": f"eq.{user_ctx['id']}", "is_read": "eq.true"},
    )
    return {"deleted_count": len(deleted)}


def send_test_notification(
    user_ctx: dict[str, Any],
    *,
    channel: str = "both",
    category: str = "budgets",
) -> dict[str, Any]:
    priority_map = {
        "transactions": "success",
        "budgets": "warning",
        "reminders": "informational",
        "reports": "success",
        "security": "critical",
    }
    res = dispatch_notification(
        user_ctx,
        category=category,
        priority=priority_map.get(category, "informational"),
        event_type="notification.test",
        title=f"Fintrace Test {category.capitalize()} Notification",
        message="Your notification preferences, priority badges, and delivery channels are configured properly.",
        action_url="/notifications",
        force_security=(category == "security"),
        send_email=(channel in ("email", "both")),
    )
    return res
