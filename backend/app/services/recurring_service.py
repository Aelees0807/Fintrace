from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import logging
import math
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.schemas.recurring_transaction import (
    OccurrenceConfirmSchema,
    OccurrencePostponeSchema,
    OccurrenceSkipSchema,
    RecurringTransactionCreateSchema,
    RecurringTransactionUpdateSchema,
)
from app.services.analytics_service import TWO_PLACES, ZERO, _dec, _fmt, _inr_text
from app.services.budget_service import sync_budget_alerts_safe
from app.services.recurrence_scheduler import (
    GENERATION_MODES,
    RECURRENCE_FREQUENCIES,
    RECURRING_STATUSES,
    compute_next_due_and_status,
    project_upcoming_dates,
    resolve_interval_and_unit,
)
from app.services.transaction_service import (
    _validate_iso_date,
    _validate_uuid_param,
    _verify_category_access,
)
from app.utils.constants import PAYMENT_METHOD_CHANNEL_MAP, TRANSACTION_TYPES, resolve_and_validate_channel
from app.utils.supabase_rest import (
    SupabaseRestError,
    rest_delete,
    rest_get,
    rest_patch,
    rest_post,
    rest_rpc,
)

logger = logging.getLogger("fintrace.recurring")

RECURRING_SELECT = (
    "id,user_id,title,description,notes,amount,transaction_type,category_id,"
    "payment_method,transaction_channel,recurrence_frequency,recurrence_interval,recurrence_unit,"
    "start_date,end_date,next_due_date,last_generated_date,generation_mode,reminder_days_before,"
    "status,timezone,created_at,updated_at,"
    "category:categories(id,name,icon,color,type,is_default)"
)


def _today_in_tz(tz_name: str | None) -> date:
    cleaned = (tz_name or "Asia/Kolkata").strip() or "Asia/Kolkata"
    try:
        tz = ZoneInfo(cleaned)
    except ZoneInfoNotFoundError:
        try:
            tz = ZoneInfo("Asia/Kolkata")
        except ZoneInfoNotFoundError:
            tz = timezone(timedelta(hours=5, minutes=30))
    return datetime.now(tz).date()


def _serialize_schedule(row: dict[str, Any]) -> dict[str, Any]:
    amt = _dec(row.get("amount"))
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "title": row["title"],
        "description": row.get("description"),
        "notes": row.get("notes"),
        "amount": _fmt(amt),
        "transaction_type": row["transaction_type"],
        "category_id": row["category_id"],
        "category": row.get("category"),
        "payment_method": row["payment_method"],
        "transaction_channel": row["transaction_channel"],
        "recurrence_frequency": row["recurrence_frequency"],
        "recurrence_interval": int(row.get("recurrence_interval") or 1),
        "recurrence_unit": row.get("recurrence_unit") or "months",
        "start_date": str(row["start_date"]),
        "end_date": str(row["end_date"]) if row.get("end_date") else None,
        "next_due_date": str(row["next_due_date"]) if row.get("next_due_date") else None,
        "last_generated_date": str(row["last_generated_date"]) if row.get("last_generated_date") else None,
        "generation_mode": row.get("generation_mode") or "auto",
        "reminder_days_before": row.get("reminder_days_before"),
        "status": row["status"],
        "timezone": row.get("timezone") or "Asia/Kolkata",
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def _monthly_equivalent(schedule: dict[str, Any]) -> Decimal:
    amt = _dec(schedule.get("amount"))
    freq = schedule.get("recurrence_frequency", "monthly")
    interval = int(schedule.get("recurrence_interval") or 1)
    unit = schedule.get("recurrence_unit") or "months"
    eff_int, eff_unit = resolve_interval_and_unit(freq, interval, unit)

    if eff_unit == "days":
        factor = Decimal("30") / Decimal(eff_int)
    elif eff_unit == "weeks":
        factor = Decimal("4.33") / Decimal(eff_int)
    elif eff_unit == "months":
        factor = Decimal("1") / Decimal(eff_int)
    else:
        factor = Decimal("1") / Decimal(12 * eff_int)
    return (amt * factor).quantize(TWO_PLACES)


def get_recurring_reminder_preferences(user_ctx: dict[str, Any]) -> dict[str, Any]:
    rows, _ = rest_get(
        "notification_preferences",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("select", "user_id,recurring_reminders_enabled"),
        ],
    )
    if not rows:
        return {"recurring_reminders_enabled": True}
    return {"recurring_reminders_enabled": bool(rows[0].get("recurring_reminders_enabled", True))}


def update_recurring_reminder_preferences(user_ctx: dict[str, Any], enabled: bool) -> dict[str, Any]:
    existing, _ = rest_get(
        "notification_preferences",
        user_ctx["access_token"],
        params=[("user_id", f"eq.{user_ctx['id']}"), ("select", "id")],
    )
    if existing:
        rest_patch(
            "notification_preferences",
            user_ctx["access_token"],
            params={"user_id": f"eq.{user_ctx['id']}"},
            json_body={
                "recurring_reminders_enabled": bool(enabled),
                "recurring_reminders": bool(enabled),
            },
        )
    else:
        rest_post(
            "notification_preferences",
            user_ctx["access_token"],
            json_body={
                "user_id": user_ctx["id"],
                "recurring_reminders_enabled": bool(enabled),
                "recurring_reminders": bool(enabled),
            },
        )
    return {"recurring_reminders_enabled": bool(enabled)}


def _build_reminder_copy(schedule: dict[str, Any], due_date: date, days_before: int) -> tuple[str, str]:
    amt_str = _inr_text(_dec(schedule["amount"]))
    kind = "income" if schedule["transaction_type"] == "income" else "bill/expense"
    if days_before == 0:
        when_label = "due today"
    elif days_before == 1:
        when_label = "due tomorrow"
    else:
        when_label = f"due in {days_before} days"

    title = f"Upcoming {schedule['title']} ({when_label})"
    message = (
        f"Recurring {kind} of {amt_str} is scheduled for {due_date.isoformat()} "
        f"({schedule['generation_mode'].title()} mode)."
    )
    return title, message


def sync_reminders_for_user(user_ctx: dict[str, Any], schedules: list[dict[str, Any]] | None = None) -> int:
    prefs = get_recurring_reminder_preferences(user_ctx)
    if not prefs["recurring_reminders_enabled"]:
        return 0

    if schedules is None:
        rows, _ = rest_get(
            "recurring_transactions",
            user_ctx["access_token"],
            params=[
                ("select", RECURRING_SELECT),
                ("user_id", f"eq.{user_ctx['id']}"),
                ("status", "eq.active"),
            ],
        )
        schedules = [_serialize_schedule(r) for r in rows]

    existing_rems, _ = rest_get(
        "recurring_reminders",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("select", "recurring_transaction_id,scheduled_date,days_before"),
        ],
    )
    existing_keys = {
        (str(r["recurring_transaction_id"]), str(r["scheduled_date"]), int(r["days_before"]))
        for r in existing_rems
    }

    created = 0
    for s in schedules:
        if s["status"] != "active" or not s.get("next_due_date") or s.get("reminder_days_before") is None:
            continue
        days_before = int(s["reminder_days_before"])
        due_d = date.fromisoformat(s["next_due_date"])
        today_local = _today_in_tz(s.get("timezone"))
        trigger_start = due_d - timedelta(days=days_before)

        if trigger_start <= today_local <= due_d:
            key = (str(s["id"]), s["next_due_date"], days_before)
            if key in existing_keys:
                continue
            title, message = _build_reminder_copy(s, due_d, days_before)
            try:
                rest_post(
                    "recurring_reminders",
                    user_ctx["access_token"],
                    json_body={
                        "user_id": user_ctx["id"],
                        "recurring_transaction_id": s["id"],
                        "scheduled_date": s["next_due_date"],
                        "days_before": days_before,
                        "title": title,
                        "message": message,
                    },
                )
                existing_keys.add(key)
                created += 1
            except SupabaseRestError as exc:
                if exc.status_code != 409:
                    raise
    return created


def sync_reminders_safe(user_ctx: dict[str, Any], schedules: list[dict[str, Any]] | None = None) -> None:
    try:
        sync_reminders_for_user(user_ctx, schedules)
    except Exception as exc:
        logger.warning("Skipped recurring reminder sync: %s", type(exc).__name__)


def _sync_due_manual_pending_for_user(user_ctx: dict[str, Any], schedules: list[dict[str, Any]]) -> None:
    """Create pending occurrence rows (without generating transactions) for due manual schedules."""
    existing_occ, _ = rest_get(
        "recurring_occurrences",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("select", "recurring_transaction_id,scheduled_date"),
        ],
    )
    occ_keys = {(str(o["recurring_transaction_id"]), str(o["scheduled_date"])) for o in existing_occ}

    for s in schedules:
        if s["status"] != "active" or s["generation_mode"] != "manual" or not s.get("next_due_date"):
            continue
        due_d = date.fromisoformat(s["next_due_date"])
        today_local = _today_in_tz(s.get("timezone"))
        if due_d <= today_local:
            key = (str(s["id"]), s["next_due_date"])
            if key not in occ_keys:
                try:
                    rest_post(
                        "recurring_occurrences",
                        user_ctx["access_token"],
                        json_body={
                            "recurring_transaction_id": s["id"],
                            "user_id": user_ctx["id"],
                            "scheduled_date": s["next_due_date"],
                            "status": "pending",
                        },
                    )
                    occ_keys.add(key)
                except SupabaseRestError as exc:
                    if exc.status_code != 409:
                        raise


def list_recurring_transactions(
    user_ctx: dict[str, Any],
    query: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    try:
        page = max(1, int(query.get("page", 1)))
        per_page = int(query.get("per_page", 20))
    except (TypeError, ValueError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", "Pagination parameters must be integers.", 400) from exc

    if per_page < 1 or per_page > 100:
        raise SupabaseRestError("VALIDATION_ERROR", "per_page must be between 1 and 100.", 400)

    params: list[tuple[str, str]] = [
        ("select", RECURRING_SELECT),
        ("user_id", f"eq.{user_ctx['id']}"),
        ("order", "status.asc,next_due_date.asc.nullslast,created_at.desc"),
    ]

    status_filter = (query.get("status") or "").strip().lower()
    if status_filter:
        if status_filter not in RECURRING_STATUSES:
            raise SupabaseRestError("VALIDATION_ERROR", "Invalid status filter.", 400)
        params.append(("status", f"eq.{status_filter}"))

    txn_type = (query.get("transaction_type") or query.get("type") or "").strip().lower()
    if txn_type:
        if txn_type not in TRANSACTION_TYPES:
            raise SupabaseRestError("VALIDATION_ERROR", "Invalid transaction_type filter.", 400)
        params.append(("transaction_type", f"eq.{txn_type}"))

    gen_mode = (query.get("generation_mode") or "").strip().lower()
    if gen_mode:
        if gen_mode not in GENERATION_MODES:
            raise SupabaseRestError("VALIDATION_ERROR", "Invalid generation_mode filter.", 400)
        params.append(("generation_mode", f"eq.{gen_mode}"))

    freq = (query.get("frequency") or query.get("recurrence_frequency") or "").strip().lower()
    if freq:
        if freq not in RECURRENCE_FREQUENCIES:
            raise SupabaseRestError("VALIDATION_ERROR", "Invalid frequency filter.", 400)
        params.append(("recurrence_frequency", f"eq.{freq}"))

    rows, _ = rest_get("recurring_transactions", user_ctx["access_token"], params=params)
    items = [_serialize_schedule(r) for r in rows]

    # Compute summary across unfiltered active schedules if requested or from fetched rows
    all_rows, _ = rest_get(
        "recurring_transactions",
        user_ctx["access_token"],
        params=[
            ("select", RECURRING_SELECT),
            ("user_id", f"eq.{user_ctx['id']}"),
        ],
    )
    all_items = [_serialize_schedule(r) for r in all_rows]
    sync_reminders_safe(user_ctx, all_items)

    active_items = [s for s in all_items if s["status"] == "active"]
    monthly_expense = sum(
        (_monthly_equivalent(s) for s in active_items if s["transaction_type"] == "expense"),
        ZERO,
    ).quantize(TWO_PLACES)
    monthly_income = sum(
        (_monthly_equivalent(s) for s in active_items if s["transaction_type"] == "income"),
        ZERO,
    ).quantize(TWO_PLACES)

    total = len(items)
    total_pages = max(1, math.ceil(total / per_page)) if total > 0 else 1
    offset = (page - 1) * per_page

    meta = {
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
        "summary": {
            "total_count": len(all_items),
            "active_count": len(active_items),
            "paused_count": sum(1 for s in all_items if s["status"] == "paused"),
            "cancelled_count": sum(1 for s in all_items if s["status"] == "cancelled"),
            "completed_count": sum(1 for s in all_items if s["status"] == "completed"),
            "monthly_recurring_expense": _fmt(monthly_expense),
            "monthly_recurring_income": _fmt(monthly_income),
        },
    }
    return items[offset : offset + per_page], meta


def get_recurring_transaction_by_id(user_ctx: dict[str, Any], schedule_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid_param(schedule_id, "recurring_transaction_id")
    rows, _ = rest_get(
        "recurring_transactions",
        user_ctx["access_token"],
        params=[
            ("id", f"eq.{valid_id}"),
            ("user_id", f"eq.{user_ctx['id']}"),
            ("select", RECURRING_SELECT),
        ],
    )
    if not rows:
        raise SupabaseRestError("NOT_FOUND", "Recurring transaction schedule not found.", 404)
    return _serialize_schedule(rows[0])


def create_recurring_transaction(
    user_ctx: dict[str, Any],
    schema: RecurringTransactionCreateSchema,
) -> dict[str, Any]:
    if schema.transaction_channel is None:
        raise SupabaseRestError(
            "VALIDATION_ERROR",
            "transaction_channel is required ('online' or 'offline').",
            400,
        )

    ok, resolved_channel, err_msg = resolve_and_validate_channel(
        schema.payment_method,
        schema.transaction_channel,
    )
    if not ok or not resolved_channel:
        raise SupabaseRestError("INVALID_PAYMENT_CHANNEL", err_msg or "Invalid payment-channel combination.", 400)

    _verify_category_access(user_ctx, schema.category_id, schema.transaction_type)
    eff_interval, eff_unit = resolve_interval_and_unit(
        schema.recurrence_frequency,
        schema.recurrence_interval,
        schema.recurrence_unit,
    )

    insert_payload = {
        "user_id": user_ctx["id"],
        "title": schema.title,
        "description": schema.description,
        "notes": schema.notes,
        "amount": str(schema.amount),
        "transaction_type": schema.transaction_type,
        "category_id": schema.category_id,
        "payment_method": schema.payment_method,
        "transaction_channel": resolved_channel,
        "recurrence_frequency": schema.recurrence_frequency,
        "recurrence_interval": eff_interval,
        "recurrence_unit": eff_unit,
        "start_date": schema.start_date.isoformat(),
        "end_date": schema.end_date.isoformat() if schema.end_date else None,
        "next_due_date": schema.start_date.isoformat(),
        "generation_mode": schema.generation_mode,
        "reminder_days_before": schema.reminder_days_before,
        "status": "active",
        "timezone": schema.timezone,
    }

    created = rest_post("recurring_transactions", user_ctx["access_token"], json_body=insert_payload)
    schedule = get_recurring_transaction_by_id(user_ctx, created[0]["id"])
    _sync_due_manual_pending_for_user(user_ctx, [schedule])
    sync_reminders_safe(user_ctx, [schedule])
    return schedule


def update_recurring_transaction(
    user_ctx: dict[str, Any],
    schedule_id: str,
    schema: RecurringTransactionUpdateSchema,
) -> dict[str, Any]:
    existing = get_recurring_transaction_by_id(user_ctx, schedule_id)
    updates = schema.model_dump(exclude_unset=True)
    updates.pop("apply_scope", None)
    if not updates:
        raise SupabaseRestError("EMPTY_UPDATE", "Provide at least one field to update.", 400)

    next_type = updates.get("transaction_type", existing["transaction_type"])
    next_cat = updates.get("category_id", existing["category_id"])
    next_method = updates.get("payment_method", existing["payment_method"])

    if "transaction_channel" in updates and updates["transaction_channel"] is not None:
        next_channel = updates["transaction_channel"]
    elif "payment_method" in updates and PAYMENT_METHOD_CHANNEL_MAP.get(next_method) is not None:
        next_channel = PAYMENT_METHOD_CHANNEL_MAP[next_method]
        updates["transaction_channel"] = next_channel
    else:
        next_channel = existing["transaction_channel"]

    ok, resolved_channel, err_msg = resolve_and_validate_channel(next_method, next_channel)
    if not ok or not resolved_channel:
        raise SupabaseRestError("INVALID_PAYMENT_CHANNEL", err_msg or "Invalid payment-channel combination.", 400)
    if "payment_method" in updates or "transaction_channel" in updates:
        updates["transaction_channel"] = resolved_channel

    if "category_id" in updates or "transaction_type" in updates:
        _verify_category_access(user_ctx, next_cat, next_type)

    next_start = updates.get("start_date") or date.fromisoformat(existing["start_date"])
    next_end = (
        updates["end_date"]
        if "end_date" in updates
        else (date.fromisoformat(existing["end_date"]) if existing.get("end_date") else None)
    )
    if next_end is not None and next_end < next_start:
        raise SupabaseRestError("VALIDATION_ERROR", "end_date cannot be earlier than start_date.", 400)

    next_freq = updates.get("recurrence_frequency", existing["recurrence_frequency"])
    next_interval = updates.get("recurrence_interval", existing["recurrence_interval"])
    next_unit = updates.get("recurrence_unit", existing["recurrence_unit"])
    eff_int, eff_unit = resolve_interval_and_unit(next_freq, next_interval, next_unit)

    db_payload: dict[str, Any] = {}
    for k, v in updates.items():
        if k == "amount" and v is not None:
            db_payload[k] = str(v)
        elif k in ("start_date", "end_date", "next_due_date"):
            db_payload[k] = v.isoformat() if v is not None else None
        else:
            db_payload[k] = v

    if "recurrence_frequency" in updates or "recurrence_interval" in updates or "recurrence_unit" in updates:
        db_payload["recurrence_interval"] = eff_int
        db_payload["recurrence_unit"] = eff_unit

    if "start_date" in updates and existing.get("last_generated_date") is None and "next_due_date" not in updates:
        db_payload["next_due_date"] = next_start.isoformat()

    patched = rest_patch(
        "recurring_transactions",
        user_ctx["access_token"],
        params={"id": f"eq.{existing['id']}", "user_id": f"eq.{user_ctx['id']}"},
        json_body=db_payload,
    )
    if not patched:
        raise SupabaseRestError("NOT_FOUND", "Recurring transaction schedule not found.", 404)

    # Note: Existing rows in public.transactions are intentionally NEVER mutated.
    updated = get_recurring_transaction_by_id(user_ctx, existing["id"])
    sync_reminders_safe(user_ctx, [updated])
    return updated


def pause_recurring_transaction(user_ctx: dict[str, Any], schedule_id: str) -> dict[str, Any]:
    existing = get_recurring_transaction_by_id(user_ctx, schedule_id)
    if existing["status"] == "cancelled":
        raise SupabaseRestError("INVALID_STATE", "Cancelled schedules cannot be paused.", 400)
    if existing["status"] == "completed":
        raise SupabaseRestError("INVALID_STATE", "Completed schedules cannot be paused.", 400)

    rest_patch(
        "recurring_transactions",
        user_ctx["access_token"],
        params={"id": f"eq.{existing['id']}", "user_id": f"eq.{user_ctx['id']}"},
        json_body={"status": "paused"},
    )
    return get_recurring_transaction_by_id(user_ctx, existing["id"])


def resume_recurring_transaction(user_ctx: dict[str, Any], schedule_id: str) -> dict[str, Any]:
    existing = get_recurring_transaction_by_id(user_ctx, schedule_id)
    if existing["status"] != "paused":
        raise SupabaseRestError("INVALID_STATE", "Only paused schedules can be resumed.", 400)

    end_d = date.fromisoformat(existing["end_date"]) if existing.get("end_date") else None
    next_due = date.fromisoformat(existing["next_due_date"]) if existing.get("next_due_date") else None
    if next_due is not None and end_d is not None and next_due > end_d:
        raise SupabaseRestError("INVALID_STATE", "Schedule end_date has already passed.", 400)

    rest_patch(
        "recurring_transactions",
        user_ctx["access_token"],
        params={"id": f"eq.{existing['id']}", "user_id": f"eq.{user_ctx['id']}"},
        json_body={"status": "active"},
    )
    resumed = get_recurring_transaction_by_id(user_ctx, existing["id"])
    _sync_due_manual_pending_for_user(user_ctx, [resumed])
    sync_reminders_safe(user_ctx, [resumed])
    return resumed


def cancel_recurring_transaction(user_ctx: dict[str, Any], schedule_id: str) -> dict[str, Any]:
    existing = get_recurring_transaction_by_id(user_ctx, schedule_id)
    if existing["status"] == "cancelled":
        return existing

    # Cancellation stops future generation without touching past transactions
    rest_patch(
        "recurring_transactions",
        user_ctx["access_token"],
        params={"id": f"eq.{existing['id']}", "user_id": f"eq.{user_ctx['id']}"},
        json_body={"status": "cancelled", "next_due_date": None},
    )
    return get_recurring_transaction_by_id(user_ctx, existing["id"])


def delete_recurring_transaction(user_ctx: dict[str, Any], schedule_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid_param(schedule_id, "recurring_transaction_id")
    # Deleting sets transactions.recurring_transaction_id = NULL via ON DELETE SET NULL; historical transactions remain intact
    deleted = rest_delete(
        "recurring_transactions",
        user_ctx["access_token"],
        params={"id": f"eq.{valid_id}", "user_id": f"eq.{user_ctx['id']}"},
    )
    if not deleted:
        raise SupabaseRestError("NOT_FOUND", "Recurring transaction schedule not found.", 404)
    return {"deleted_id": valid_id}


def list_recurring_occurrences(
    user_ctx: dict[str, Any],
    schedule_id: str,
    query: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    schedule = get_recurring_transaction_by_id(user_ctx, schedule_id)
    try:
        page = max(1, int(query.get("page", 1)))
        per_page = int(query.get("per_page", 20))
    except (TypeError, ValueError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", "Pagination parameters must be integers.", 400) from exc

    if per_page < 1 or per_page > 100:
        raise SupabaseRestError("VALIDATION_ERROR", "per_page must be between 1 and 100.", 400)

    params: list[tuple[str, str]] = [
        ("select", "id,recurring_transaction_id,user_id,scheduled_date,transaction_id,status,attempt_count,error_message,next_retry_at,processed_at,created_at,updated_at"),
        ("recurring_transaction_id", f"eq.{schedule['id']}"),
        ("user_id", f"eq.{user_ctx['id']}"),
        ("order", "scheduled_date.desc,created_at.desc"),
    ]
    occ_status = (query.get("status") or "").strip().lower()
    if occ_status:
        if occ_status not in ("pending", "generated", "skipped", "failed"):
            raise SupabaseRestError("VALIDATION_ERROR", "Invalid occurrence status filter.", 400)
        params.append(("status", f"eq.{occ_status}"))

    offset = (page - 1) * per_page
    rows, total = rest_get(
        "recurring_occurrences",
        user_ctx["access_token"],
        params=params,
        range_header=f"{offset}-{offset + per_page - 1}",
        count_exact=True,
    )
    total_count = total if total is not None else len(rows)
    total_pages = max(1, math.ceil(total_count / per_page)) if total_count > 0 else 1

    meta = {
        "page": page,
        "per_page": per_page,
        "total": total_count,
        "total_pages": total_pages,
        "schedule": schedule,
    }
    return rows, meta


def confirm_recurring_occurrence(
    user_ctx: dict[str, Any],
    schedule_id: str,
    schema: OccurrenceConfirmSchema,
) -> dict[str, Any]:
    schedule = get_recurring_transaction_by_id(user_ctx, schedule_id)
    if schedule["status"] != "active":
        raise SupabaseRestError(
            "INVALID_STATE",
            f"Cannot confirm occurrence for a '{schedule['status']}' schedule.",
            400,
        )

    target_date_str = (
        schema.scheduled_date.isoformat()
        if schema.scheduled_date
        else schedule.get("next_due_date")
    )
    if not target_date_str:
        raise SupabaseRestError("INVALID_STATE", "Schedule has no due occurrence to confirm.", 400)

    target_d = date.fromisoformat(target_date_str)
    if schema.category_id:
        _verify_category_access(user_ctx, schema.category_id, schedule["transaction_type"])

    start_d = date.fromisoformat(schedule["start_date"])
    end_d = date.fromisoformat(schedule["end_date"]) if schedule.get("end_date") else None
    next_due_d, next_status = compute_next_due_and_status(
        start_date=start_d,
        current_due_date=target_d,
        end_date=end_d,
        frequency=schedule["recurrence_frequency"],
        interval=schedule["recurrence_interval"],
        unit=schedule["recurrence_unit"],
    )

    rpc_rows = rest_rpc(
        "execute_recurring_occurrence",
        user_ctx["access_token"],
        params={
            "p_recurring_id": schedule["id"],
            "p_scheduled_date": target_d.isoformat(),
            "p_next_due_date": next_due_d.isoformat() if next_due_d else None,
            "p_next_status": next_status,
            "p_override_title": schema.title,
            "p_override_amount": str(schema.amount) if schema.amount is not None else None,
            "p_override_category_id": schema.category_id,
            "p_override_txn_date": schema.transaction_date.isoformat() if schema.transaction_date else None,
        },
    )
    result = rpc_rows[0] if rpc_rows else {"created": False}
    if not result.get("created"):
        raise SupabaseRestError(
            "DUPLICATE_OCCURRENCE",
            f"Occurrence for {target_d.isoformat()} has already been processed.",
            409,
        )

    sync_budget_alerts_safe(user_ctx)
    updated_schedule = get_recurring_transaction_by_id(user_ctx, schedule["id"])
    from app.services.insights.context_loader import invalidate_user_insights_cache
    from app.services.insights.context_loader import invalidate_user_insights_cache
    from app.services.notification_service import dispatch_notification_safe

    invalidate_user_insights_cache(user_ctx["id"])

    invalidate_user_insights_cache(user_ctx["id"])

    dispatch_notification_safe(
        user_ctx,
        category="transactions",
        priority="success",
        event_type="recurring.occurrence_generated",
        title=f"Recurring {schedule['title']} Generated",
        message=f"Your recurring {schedule['title']} transaction for {target_d.isoformat()} was generated successfully.",
        related_entity_type="recurring_transaction",
        related_entity_id=schedule["id"],
        action_url="/recurring",
        idempotency_key=f"rec-gen:{schedule['id']}:{target_d.isoformat()}",
    )
    return {
        "created": True,
        "occurrence_id": result.get("occurrence_id"),
        "transaction_id": result.get("transaction_id"),
        "scheduled_date": target_d.isoformat(),
        "schedule": updated_schedule,
    }


def skip_recurring_occurrence(
    user_ctx: dict[str, Any],
    schedule_id: str,
    schema: OccurrenceSkipSchema,
) -> dict[str, Any]:
    schedule = get_recurring_transaction_by_id(user_ctx, schedule_id)
    if schedule["status"] != "active":
        raise SupabaseRestError(
            "INVALID_STATE",
            f"Cannot skip occurrence for a '{schedule['status']}' schedule.",
            400,
        )

    target_date_str = (
        schema.scheduled_date.isoformat()
        if schema.scheduled_date
        else schedule.get("next_due_date")
    )
    if not target_date_str:
        raise SupabaseRestError("INVALID_STATE", "Schedule has no pending occurrence to skip.", 400)

    target_d = date.fromisoformat(target_date_str)
    existing_occ, _ = rest_get(
        "recurring_occurrences",
        user_ctx["access_token"],
        params=[
            ("recurring_transaction_id", f"eq.{schedule['id']}"),
            ("scheduled_date", f"eq.{target_d.isoformat()}"),
            ("select", "id,status"),
        ],
    )
    if existing_occ:
        if existing_occ[0]["status"] == "generated":
            raise SupabaseRestError("DUPLICATE_OCCURRENCE", "Generated occurrences cannot be skipped.", 409)
        if existing_occ[0]["status"] == "skipped":
            raise SupabaseRestError("DUPLICATE_OCCURRENCE", "Occurrence has already been skipped.", 409)
        occ_row = rest_patch(
            "recurring_occurrences",
            user_ctx["access_token"],
            params={"id": f"eq.{existing_occ[0]['id']}", "user_id": f"eq.{user_ctx['id']}"},
            json_body={"status": "skipped", "processed_at": datetime.now(timezone.utc).isoformat()},
        )[0]
    else:
        occ_row = rest_post(
            "recurring_occurrences",
            user_ctx["access_token"],
            json_body={
                "recurring_transaction_id": schedule["id"],
                "user_id": user_ctx["id"],
                "scheduled_date": target_d.isoformat(),
                "status": "skipped",
                "processed_at": datetime.now(timezone.utc).isoformat(),
            },
        )[0]

    start_d = date.fromisoformat(schedule["start_date"])
    end_d = date.fromisoformat(schedule["end_date"]) if schedule.get("end_date") else None
    next_due_d, next_status = compute_next_due_and_status(
        start_date=start_d,
        current_due_date=target_d,
        end_date=end_d,
        frequency=schedule["recurrence_frequency"],
        interval=schedule["recurrence_interval"],
        unit=schedule["recurrence_unit"],
    )

    rest_patch(
        "recurring_transactions",
        user_ctx["access_token"],
        params={"id": f"eq.{schedule['id']}", "user_id": f"eq.{user_ctx['id']}"},
        json_body={
            "next_due_date": next_due_d.isoformat() if next_due_d else None,
            "status": next_status,
        },
    )

    from app.services.insights.context_loader import invalidate_user_insights_cache
    from app.services.notification_service import dispatch_notification_safe

    invalidate_user_insights_cache(user_ctx["id"])

    dispatch_notification_safe(
        user_ctx,
        category="reminders",
        priority="informational",
        event_type="recurring.occurrence_skipped",
        title=f"Recurring {schedule['title']} Skipped",
        message=f"Scheduled occurrence on {target_d.isoformat()} was skipped as requested.",
        related_entity_type="recurring_transaction",
        related_entity_id=schedule["id"],
        action_url="/recurring",
        idempotency_key=f"rec-skip:{schedule['id']}:{target_d.isoformat()}",
    )

    return {
        "skipped": True,
        "occurrence": occ_row,
        "schedule": get_recurring_transaction_by_id(user_ctx, schedule["id"]),
    }


def postpone_recurring_occurrence(
    user_ctx: dict[str, Any],
    schedule_id: str,
    schema: OccurrencePostponeSchema,
) -> dict[str, Any]:
    schedule = get_recurring_transaction_by_id(user_ctx, schedule_id)
    if schedule["status"] != "active":
        raise SupabaseRestError("INVALID_STATE", "Only active schedules can be postponed.", 400)

    current_due_str = (
        schema.scheduled_date.isoformat()
        if schema.scheduled_date
        else schedule.get("next_due_date")
    )
    if not current_due_str:
        raise SupabaseRestError("INVALID_STATE", "No due date available to postpone.", 400)

    current_due = date.fromisoformat(current_due_str)
    if schema.new_due_date <= current_due:
        raise SupabaseRestError(
            "VALIDATION_ERROR",
            "new_due_date must be later than the current scheduled date.",
            400,
        )

    if schedule.get("end_date") and schema.new_due_date > date.fromisoformat(schedule["end_date"]):
        raise SupabaseRestError(
            "VALIDATION_ERROR",
            "new_due_date cannot exceed schedule end_date.",
            400,
        )

    existing_occ, _ = rest_get(
        "recurring_occurrences",
        user_ctx["access_token"],
        params=[
            ("recurring_transaction_id", f"eq.{schedule['id']}"),
            ("scheduled_date", f"eq.{current_due.isoformat()}"),
            ("select", "id,status"),
        ],
    )
    if existing_occ:
        if existing_occ[0]["status"] in ("generated", "skipped"):
            raise SupabaseRestError("INVALID_STATE", "Already processed occurrence cannot be postponed.", 409)
        rest_patch(
            "recurring_occurrences",
            user_ctx["access_token"],
            params={"id": f"eq.{existing_occ[0]['id']}", "user_id": f"eq.{user_ctx['id']}"},
            json_body={"scheduled_date": schema.new_due_date.isoformat()},
        )

    rest_patch(
        "recurring_transactions",
        user_ctx["access_token"],
        params={"id": f"eq.{schedule['id']}", "user_id": f"eq.{user_ctx['id']}"},
        json_body={"next_due_date": schema.new_due_date.isoformat()},
    )
    return get_recurring_transaction_by_id(user_ctx, schedule["id"])


def get_upcoming_recurring(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    try:
        horizon_days = max(1, min(180, int(query.get("days", 30))))
    except (TypeError, ValueError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", "days must be an integer.", 400) from exc

    txn_type = (query.get("transaction_type") or "").strip().lower()
    if txn_type and txn_type not in TRANSACTION_TYPES:
        raise SupabaseRestError("VALIDATION_ERROR", "Invalid transaction_type filter.", 400)

    rows, _ = rest_get(
        "recurring_transactions",
        user_ctx["access_token"],
        params=[
            ("select", RECURRING_SELECT),
            ("user_id", f"eq.{user_ctx['id']}"),
            ("status", "eq.active"),
            ("order", "next_due_date.asc.nullslast"),
        ],
    )
    schedules = [_serialize_schedule(r) for r in rows]
    _sync_due_manual_pending_for_user(user_ctx, schedules)
    sync_reminders_safe(user_ctx, schedules)

    failed_rows, _ = rest_get(
        "recurring_occurrences",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("status", "eq.failed"),
            ("order", "scheduled_date.desc"),
        ],
    )

    pending_manual = []
    upcoming_items = []
    overdue_items = []

    for s in schedules:
        if txn_type and s["transaction_type"] != txn_type:
            continue
        if not s.get("next_due_date"):
            continue

        today_local = _today_in_tz(s.get("timezone"))
        horizon_end = today_local + timedelta(days=horizon_days)
        due_d = date.fromisoformat(s["next_due_date"])
        days_until = (due_d - today_local).days

        entry = {
            "recurring_transaction_id": s["id"],
            "title": s["title"],
            "amount": s["amount"],
            "transaction_type": s["transaction_type"],
            "category": s["category"],
            "payment_method": s["payment_method"],
            "transaction_channel": s["transaction_channel"],
            "recurrence_frequency": s["recurrence_frequency"],
            "generation_mode": s["generation_mode"],
            "due_date": s["next_due_date"],
            "days_until_due": days_until,
            "is_overdue": due_d < today_local,
            "is_due_today": due_d == today_local,
        }

        if due_d <= today_local:
            if s["generation_mode"] == "manual":
                pending_manual.append(entry)
            if due_d < today_local:
                overdue_items.append(entry)
            else:
                upcoming_items.append(entry)
        elif due_d <= horizon_end:
            upcoming_items.append(entry)

    return {
        "pending_confirmations": pending_manual,
        "overdue": overdue_items,
        "upcoming": upcoming_items,
        "failed_occurrences": failed_rows,
        "counts": {
            "pending_count": len(pending_manual),
            "overdue_count": len(overdue_items),
            "upcoming_count": len(upcoming_items),
            "failed_count": len(failed_rows),
        },
    }


def get_recurring_calendar(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    today_default = _today_in_tz("Asia/Kolkata")
    start_str = _validate_iso_date(query.get("start_date"), "start_date") or today_default.replace(day=1).isoformat()
    end_str = _validate_iso_date(query.get("end_date"), "end_date") or (today_default + timedelta(days=60)).isoformat()

    start_d = date.fromisoformat(start_str)
    end_d = date.fromisoformat(end_str)
    if end_d < start_d:
        raise SupabaseRestError("VALIDATION_ERROR", "end_date cannot be earlier than start_date.", 400)

    txn_type = (query.get("transaction_type") or "all").strip().lower()
    if txn_type not in ("all", "income", "expense"):
        raise SupabaseRestError("VALIDATION_ERROR", "transaction_type must be all, income, or expense.", 400)

    status_filter = (query.get("status") or "all").strip().lower()
    if status_filter not in ("all", "upcoming", "overdue", "completed"):
        raise SupabaseRestError("VALIDATION_ERROR", "status must be all, upcoming, overdue, or completed.", 400)

    sched_rows, _ = rest_get(
        "recurring_transactions",
        user_ctx["access_token"],
        params=[("select", RECURRING_SELECT), ("user_id", f"eq.{user_ctx['id']}")],
    )
    schedules = [_serialize_schedule(r) for r in sched_rows]
    sched_map = {s["id"]: s for s in schedules}

    occ_rows, _ = rest_get(
        "recurring_occurrences",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("scheduled_date", f"gte.{start_str}"),
            ("scheduled_date", f"lte.{end_str}"),
            ("order", "scheduled_date.asc"),
        ],
    )

    events: list[dict[str, Any]] = []
    recorded_keys: set[tuple[str, str]] = set()

    for occ in occ_rows:
        s = sched_map.get(occ["recurring_transaction_id"])
        if not s:
            continue
        if txn_type != "all" and s["transaction_type"] != txn_type:
            continue
        recorded_keys.add((s["id"], str(occ["scheduled_date"])))
        today_local = _today_in_tz(s.get("timezone"))
        occ_d = date.fromisoformat(str(occ["scheduled_date"]))

        if occ["status"] == "generated":
            cal_state = "completed"
        elif occ["status"] == "skipped":
            cal_state = "completed"
        elif occ_d < today_local:
            cal_state = "overdue"
        else:
            cal_state = "upcoming"

        if status_filter != "all" and cal_state != status_filter:
            continue

        events.append(
            {
                "id": f"occ-{occ['id']}",
                "recurring_transaction_id": s["id"],
                "title": s["title"],
                "amount": s["amount"],
                "transaction_type": s["transaction_type"],
                "category": s["category"],
                "due_date": str(occ["scheduled_date"]),
                "generation_mode": s["generation_mode"],
                "occurrence_status": occ["status"],
                "calendar_status": cal_state,
                "transaction_id": occ.get("transaction_id"),
            }
        )

    for s in schedules:
        if s["status"] != "active":
            continue
        if txn_type != "all" and s["transaction_type"] != txn_type:
            continue
        if not s.get("next_due_date"):
            continue
        today_local = _today_in_tz(s.get("timezone"))
        proj_dates = project_upcoming_dates(
            start_date=date.fromisoformat(s["start_date"]),
            next_due_date=date.fromisoformat(s["next_due_date"]),
            end_date=date.fromisoformat(s["end_date"]) if s.get("end_date") else None,
            frequency=s["recurrence_frequency"],
            interval=s["recurrence_interval"],
            unit=s["recurrence_unit"],
            window_start=start_d,
            window_end=end_d,
        )
        for pd in proj_dates:
            pd_str = pd.isoformat()
            if (s["id"], pd_str) in recorded_keys:
                continue
            cal_state = "overdue" if pd < today_local else "upcoming"
            if status_filter != "all" and cal_state != status_filter:
                continue
            events.append(
                {
                    "id": f"proj-{s['id']}-{pd_str}",
                    "recurring_transaction_id": s["id"],
                    "title": s["title"],
                    "amount": s["amount"],
                    "transaction_type": s["transaction_type"],
                    "category": s["category"],
                    "due_date": pd_str,
                    "generation_mode": s["generation_mode"],
                    "occurrence_status": "pending" if pd <= today_local and s["generation_mode"] == "manual" else "scheduled",
                    "calendar_status": cal_state,
                    "transaction_id": None,
                }
            )

    events.sort(key=lambda e: (e["due_date"], e["title"]))
    return {
        "start_date": start_str,
        "end_date": end_str,
        "events": events,
    }


def list_recurring_reminders(
    user_ctx: dict[str, Any],
    query: dict[str, str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        page = max(1, int(query.get("page", 1)))
        per_page = int(query.get("per_page", 20))
    except (TypeError, ValueError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", "Pagination parameters must be integers.", 400) from exc

    if per_page < 1 or per_page > 100:
        raise SupabaseRestError("VALIDATION_ERROR", "per_page must be between 1 and 100.", 400)

    sync_reminders_safe(user_ctx)
    unread_only = (query.get("unread_only") or "").strip().lower() == "true"

    params: list[tuple[str, str]] = [
        ("select", "*"),
        ("user_id", f"eq.{user_ctx['id']}"),
        ("order", "is_read.asc,scheduled_date.asc,created_at.desc"),
    ]
    if unread_only:
        params.append(("is_read", "eq.false"))

    offset = (page - 1) * per_page
    rows, total = rest_get(
        "recurring_reminders",
        user_ctx["access_token"],
        params=params,
        range_header=f"{offset}-{offset + per_page - 1}",
        count_exact=True,
    )
    unread_rows, unread_total = rest_get(
        "recurring_reminders",
        user_ctx["access_token"],
        params=[("user_id", f"eq.{user_ctx['id']}"), ("is_read", "eq.false"), ("select", "id")],
        range_header="0-0",
        count_exact=True,
    )

    prefs = get_recurring_reminder_preferences(user_ctx)
    total_count = total if total is not None else len(rows)
    total_pages = max(1, math.ceil(total_count / per_page)) if total_count > 0 else 1

    return (
        {
            "reminders": rows,
            "unread_count": unread_total if unread_total is not None else len(unread_rows),
            "recurring_reminders_enabled": prefs["recurring_reminders_enabled"],
        },
        {
            "page": page,
            "per_page": per_page,
            "total": total_count,
            "total_pages": total_pages,
        },
    )


def mark_recurring_reminder_read(user_ctx: dict[str, Any], reminder_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid_param(reminder_id, "reminder_id")
    patched = rest_patch(
        "recurring_reminders",
        user_ctx["access_token"],
        params={"id": f"eq.{valid_id}", "user_id": f"eq.{user_ctx['id']}"},
        json_body={"is_read": True, "read_at": datetime.now(timezone.utc).isoformat()},
    )
    if not patched:
        raise SupabaseRestError("NOT_FOUND", "Reminder not found.", 404)
    return patched[0]


def mark_all_recurring_reminders_read(user_ctx: dict[str, Any]) -> dict[str, Any]:
    patched = rest_patch(
        "recurring_reminders",
        user_ctx["access_token"],
        params={"user_id": f"eq.{user_ctx['id']}", "is_read": "eq.false"},
        json_body={"is_read": True, "read_at": datetime.now(timezone.utc).isoformat()},
    )
    return {"marked_read_count": len(patched)}
