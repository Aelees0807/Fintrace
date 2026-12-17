from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import logging
import math
from typing import Any
import uuid
from app.schemas.budget import (
    BUDGET_PERIODS,
    BUDGET_STATUSES,
    BudgetCreateSchema,
    BudgetUpdateSchema,
)
from app.services.analytics_service import (
    HUNDRED,
    TWO_PLACES,
    ZERO,
    _dec,
    _fmt,
    _get_today_for_user,
    _inr_text,
    _month_bounds,
    _pct,
    _pct_change,
    _subtract_months,
)
from app.services.transaction_service import TRANSACTION_SELECT, _serialize_transaction
from app.utils.supabase_rest import (
    SupabaseRestError,
    rest_delete,
    rest_get,
    rest_patch,
    rest_post,
    rest_rpc,
)

logger = logging.getLogger("fintrace.budgets")

ALERT_THRESHOLDS = (
    (70, "warning"),
    (90, "critical"),
    (100, "exceeded"),
)


def _validate_uuid(raw: str | None, field_name: str) -> str | None:
    if not raw:
        return None
    try:
        return str(uuid.UUID(str(raw).strip()))
    except (ValueError, TypeError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", f"Invalid {field_name} UUID.", 400) from exc


def _parse_iso_date(raw: str | None, field_name: str) -> str | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw).strip()).isoformat()
    except ValueError as exc:
        raise SupabaseRestError("VALIDATION_ERROR", f"Invalid {field_name}; expected YYYY-MM-DD.", 400) from exc


def compute_budget_status(utilization_pct: Decimal) -> str:
    if utilization_pct >= Decimal("100.00"):
        return "exceeded"
    if utilization_pct >= Decimal("90.00"):
        return "critical"
    if utilization_pct >= Decimal("70.00"):
        return "warning"
    return "healthy"


def _serialize_budget_row(row: dict[str, Any], *, today_date: date) -> dict[str, Any]:
    amount = _dec(row.get("amount"))
    spent = _dec(row.get("spent_amount"))
    remaining = (amount - spent).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    exceeded_amt = max(ZERO, (spent - amount).quantize(TWO_PLACES, rounding=ROUND_HALF_UP))
    utilization_pct = _pct(spent, amount) if amount > ZERO else ZERO
    status = compute_budget_status(utilization_pct)

    start_str = str(row["start_date"])
    end_str = str(row["end_date"])
    start_d = date.fromisoformat(start_str)
    end_d = date.fromisoformat(end_str)

    if start_d > today_date:
        timeframe = "upcoming"
    elif start_d <= today_date <= end_d:
        timeframe = "active"
    else:
        timeframe = "completed"

    days_total = (end_d - start_d).days + 1
    if today_date < start_d:
        days_remaining = days_total
    elif today_date > end_d:
        days_remaining = 0
    else:
        days_remaining = (end_d - today_date).days + 1

    is_overall = row.get("category_id") is None
    category_obj = None
    if not is_overall:
        category_obj = {
            "id": row["category_id"],
            "name": row.get("category_name") or "Category",
            "icon": row.get("category_icon") or "circle-dot",
            "color": row.get("category_color") or "#64748B",
        }

    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "budget_type": "overall" if is_overall else "category",
        "category_id": row.get("category_id"),
        "category": category_obj,
        "scope_name": "Overall Budget" if is_overall else (category_obj["name"] if category_obj else "Category"),
        "amount": _fmt(amount),
        "spent_amount": _fmt(spent),
        "remaining_amount": _fmt(remaining),
        "exceeded_amount": _fmt(exceeded_amt),
        "utilization_pct": _fmt(utilization_pct),
        "status": status,
        "period": row["period"],
        "start_date": start_str,
        "end_date": end_str,
        "timeframe": timeframe,
        "is_active": timeframe == "active",
        "days_total": days_total,
        "days_remaining": days_remaining,
        "transaction_count": int(row.get("transaction_count") or 0),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
        "_amount_dec": amount,
        "_spent_dec": spent,
        "_remaining_dec": remaining,
        "_exceeded_dec": exceeded_amt,
        "_util_dec": utilization_pct,
    }


def _strip_internal(item: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in item.items() if not k.startswith("_")}


def _verify_expense_category(user_ctx: dict[str, Any], category_id: str) -> dict[str, Any]:
    rows, _ = rest_get(
        "categories",
        user_ctx["access_token"],
        params=[
            ("id", f"eq.{category_id}"),
            ("select", "id,user_id,name,type,is_default,icon,color"),
        ],
    )
    if not rows:
        raise SupabaseRestError(
            "INVALID_CATEGORY",
            "Selected category does not exist or is not accessible to your account.",
            400,
        )
    cat = rows[0]
    if not (cat.get("is_default") or cat.get("user_id") == user_ctx["id"]):
        raise SupabaseRestError("INVALID_CATEGORY", "Selected category is not accessible.", 403)
    if cat["type"] not in ("expense", "both"):
        raise SupabaseRestError(
            "INCOMPATIBLE_CATEGORY",
            f"Category '{cat['name']}' is for '{cat['type']}' and cannot be assigned to an expense budget.",
            400,
        )
    return cat


def _check_overlapping_budget(
    user_ctx: dict[str, Any],
    *,
    category_id: str | None,
    start_date: date,
    end_date: date,
    exclude_budget_id: str | None = None,
) -> None:
    params: list[tuple[str, str]] = [
        ("select", "id,category_id,start_date,end_date,period"),
        ("user_id", f"eq.{user_ctx['id']}"),
        ("start_date", f"lte.{end_date.isoformat()}"),
        ("end_date", f"gte.{start_date.isoformat()}"),
    ]
    if category_id is None:
        params.append(("category_id", "is.null"))
    else:
        params.append(("category_id", f"eq.{category_id}"))

    if exclude_budget_id:
        params.append(("id", f"neq.{exclude_budget_id}"))

    conflicts, _ = rest_get("budgets", user_ctx["access_token"], params=params)
    if conflicts:
        scope_label = "Overall Budget" if category_id is None else "selected category"
        raise SupabaseRestError(
            "OVERLAPPING_BUDGET",
            f"An active budget already exists for {scope_label} within an overlapping date range.",
            409,
        )


def _fetch_all_budgets_enriched(
    user_ctx: dict[str, Any],
    *,
    period: str | None = None,
    category_id: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> tuple[list[dict[str, Any]], date]:
    today_date, _ = _get_today_for_user(user_ctx)
    rows = rest_rpc(
        "budgets_with_spending",
        user_ctx["access_token"],
        params={
            "p_period": period,
            "p_category_id": category_id,
            "p_start_date": start_date,
            "p_end_date": end_date,
        },
    )
    enriched = [_serialize_budget_row(r, today_date=today_date) for r in rows]
    return enriched, today_date


def get_budget_alert_preferences(user_ctx: dict[str, Any]) -> dict[str, Any]:
    rows, _ = rest_get(
        "notification_preferences",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("select", "user_id,budget_alerts_enabled,email_notifications,report_notifications,security_notifications"),
        ],
    )
    if not rows:
        return {"budget_alerts_enabled": True}
    return {
        "budget_alerts_enabled": bool(rows[0].get("budget_alerts_enabled", True)),
    }


def update_budget_alert_preferences(user_ctx: dict[str, Any], enabled: bool) -> dict[str, Any]:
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
                "budget_alerts_enabled": bool(enabled),
                "budget_alerts": bool(enabled),
            },
        )
    else:
        rest_post(
            "notification_preferences",
            user_ctx["access_token"],
            json_body={
                "user_id": user_ctx["id"],
                "budget_alerts_enabled": bool(enabled),
                "budget_alerts": bool(enabled),
            },
        )
    return {"budget_alerts_enabled": bool(enabled)}


def _build_alert_copy(budget_item: dict[str, Any], threshold_pct: int) -> tuple[str, str]:
    scope = budget_item["scope_name"]
    amount = budget_item["_amount_dec"]
    spent = budget_item["_spent_dec"]
    remaining = budget_item["_remaining_dec"]
    exceeded = budget_item["_exceeded_dec"]
    util = budget_item["_util_dec"]

    if threshold_pct == 100:
        if exceeded > ZERO:
            return (
                f"{scope} budget exceeded",
                f"You have exceeded your {scope} budget by {_inr_text(exceeded)} ({util}% of {_inr_text(amount)}).",
            )
        return (
            f"{scope} budget reached 100%",
            f"You have used 100% of your {scope} budget ({_inr_text(spent)} of {_inr_text(amount)}).",
        )

    if threshold_pct == 90:
        return (
            f"90% alert: {scope} budget",
            f"You have only {_inr_text(max(ZERO, remaining))} remaining in your {scope} budget ({util}% used).",
        )

    return (
        f"70% alert: {scope} budget",
        f"You have used {util}% of your {scope} budget ({_inr_text(spent)} of {_inr_text(amount)}).",
    )


def sync_budget_alerts_for_user(user_ctx: dict[str, Any]) -> dict[str, Any]:
    """
    Reconcile budget threshold alerts (70%, 90%, 100%) from live expense spending.
    - Deduplicates by (budget_id, threshold_pct, period_start, period_end).
    - Removes stale alerts if transaction edits/deletes push utilization back below a threshold.
    - Respects notification_preferences.budget_alerts_enabled for generating new alerts.
    """
    prefs = get_budget_alert_preferences(user_ctx)
    alerts_enabled = prefs["budget_alerts_enabled"]

    budgets, _ = _fetch_all_budgets_enriched(user_ctx)
    existing_alerts, _ = rest_get(
        "budget_alerts",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("select", "id,budget_id,threshold_pct,period_start,period_end,is_read"),
        ],
    )

    existing_by_key: dict[tuple[str, int, str, str], dict[str, Any]] = {}
    for row in existing_alerts:
        key = (
            str(row["budget_id"]),
            int(row["threshold_pct"]),
            str(row["period_start"]),
            str(row["period_end"]),
        )
        existing_by_key[key] = row

    created_count = 0
    removed_count = 0

    for b in budgets:
        # Never fire alerts for future budgets that haven't started
        if b["timeframe"] == "upcoming":
            continue

        util = b["_util_dec"]
        for threshold_pct, level in ALERT_THRESHOLDS:
            key = (str(b["id"]), threshold_pct, b["start_date"], b["end_date"])
            already_exists = key in existing_by_key
            reached = util >= Decimal(threshold_pct)

            if reached:
                if not already_exists and alerts_enabled:
                    title, message = _build_alert_copy(b, threshold_pct)
                    try:
                        rest_post(
                            "budget_alerts",
                            user_ctx["access_token"],
                            json_body={
                                "user_id": user_ctx["id"],
                                "budget_id": b["id"],
                                "category_id": b["category_id"],
                                "threshold_pct": threshold_pct,
                                "alert_level": level,
                                "utilization_pct": str(util),
                                "budget_amount": b["amount"],
                                "spent_amount": b["spent_amount"],
                                "remaining_amount": b["remaining_amount"],
                                "title": title,
                                "message": message,
                                "period_start": b["start_date"],
                                "period_end": b["end_date"],
                            },
                        )
                        from app.services.notification_service import dispatch_notification_safe

                        priority = "critical" if threshold_pct >= 100 else "warning"
                        dispatch_notification_safe(
                            user_ctx,
                            category="budgets",
                            priority=priority,
                            event_type=f"budget.threshold_{threshold_pct}",
                            title=title,
                            message=message,
                            related_entity_type="budget",
                            related_entity_id=b["id"],
                            action_url="/budgets",
                            idempotency_key=f"budget-alert:{b['id']}:{threshold_pct}:{b['start_date']}:{b['end_date']}",
                            send_email=True,
                        )
                        created_count += 1
                    except SupabaseRestError as exc:
                        if exc.status_code != 409:
                            raise
            else:
                # Recalculate: if transaction edit/delete lowered spend below this threshold, clear stale alert
                if already_exists:
                    rest_delete(
                        "budget_alerts",
                        user_ctx["access_token"],
                        params={"id": f"eq.{existing_by_key[key]['id']}", "user_id": f"eq.{user_ctx['id']}"},
                    )
                    removed_count += 1

    return {"created": created_count, "removed": removed_count, "budget_alerts_enabled": alerts_enabled}


def sync_budget_alerts_safe(user_ctx: dict[str, Any]) -> None:
    """Best-effort alert sync triggered after transaction create/update/delete."""
    from app.services.insights.context_loader import invalidate_user_insights_cache

    invalidate_user_insights_cache(user_ctx["id"])
    try:
        sync_budget_alerts_for_user(user_ctx)
    except Exception as exc:
        logger.warning("Skipped post-transaction budget alert sync: %s", type(exc).__name__)


def list_budgets(user_ctx: dict[str, Any], query: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    try:
        page = max(1, int(query.get("page", 1)))
        per_page = int(query.get("per_page", 20))
    except (TypeError, ValueError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", "Pagination parameters must be integers.", 400) from exc

    if per_page < 1 or per_page > 100:
        raise SupabaseRestError("VALIDATION_ERROR", "per_page must be between 1 and 100.", 400)

    period = (query.get("period") or "").strip().lower() or None
    if period and period not in BUDGET_PERIODS:
        raise SupabaseRestError("VALIDATION_ERROR", "Invalid period filter.", 400)

    category_id = _validate_uuid(query.get("category_id"), "category_id")
    start_date = _parse_iso_date(query.get("start_date"), "start_date")
    end_date = _parse_iso_date(query.get("end_date"), "end_date")
    if start_date and end_date and end_date < start_date:
        raise SupabaseRestError("VALIDATION_ERROR", "end_date cannot be earlier than start_date.", 400)

    status_filter = (query.get("status") or "").strip().lower() or None
    if status_filter and status_filter not in BUDGET_STATUSES:
        raise SupabaseRestError("VALIDATION_ERROR", "Invalid status filter.", 400)

    timeframe_filter = (query.get("timeframe") or "all").strip().lower()
    if timeframe_filter not in ("active", "completed", "upcoming", "all"):
        raise SupabaseRestError("VALIDATION_ERROR", "Invalid timeframe filter.", 400)

    enriched, _ = _fetch_all_budgets_enriched(
        user_ctx,
        period=period,
        category_id=category_id,
        start_date=start_date,
        end_date=end_date,
    )

    filtered = enriched
    if status_filter:
        filtered = [b for b in filtered if b["status"] == status_filter]
    if timeframe_filter != "all":
        filtered = [b for b in filtered if b["timeframe"] == timeframe_filter]

    total = len(filtered)
    total_pages = max(1, math.ceil(total / per_page)) if total > 0 else 1
    offset = (page - 1) * per_page
    paginated = [_strip_internal(b) for b in filtered[offset : offset + per_page]]

    meta = {
        "page": page,
        "per_page": per_page,
        "total": total,
        "total_pages": total_pages,
    }
    return paginated, meta


def get_budget_by_id(user_ctx: dict[str, Any], budget_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid(budget_id, "budget_id")
    enriched, _ = _fetch_all_budgets_enriched(user_ctx)
    for item in enriched:
        if item["id"] == valid_id:
            return _strip_internal(item)
    raise SupabaseRestError("NOT_FOUND", "Budget not found.", 404)


def create_budget(user_ctx: dict[str, Any], schema: BudgetCreateSchema) -> dict[str, Any]:
    if schema.category_id is not None:
        _verify_expense_category(user_ctx, schema.category_id)

    _check_overlapping_budget(
        user_ctx,
        category_id=schema.category_id,
        start_date=schema.start_date,
        end_date=schema.end_date,
    )

    created = rest_post(
        "budgets",
        user_ctx["access_token"],
        json_body={
            "user_id": user_ctx["id"],
            "category_id": schema.category_id,
            "amount": str(schema.amount),
            "period": schema.period,
            "start_date": schema.start_date.isoformat(),
            "end_date": schema.end_date.isoformat(),
        },
    )
    sync_budget_alerts_safe(user_ctx)
    return get_budget_by_id(user_ctx, created[0]["id"])


def update_budget(
    user_ctx: dict[str, Any],
    budget_id: str,
    schema: BudgetUpdateSchema,
) -> dict[str, Any]:
    valid_id = _validate_uuid(budget_id, "budget_id")
    existing = get_budget_by_id(user_ctx, valid_id)
    updates = schema.model_dump(exclude_unset=True)
    if not updates:
        raise SupabaseRestError("EMPTY_UPDATE", "Provide at least one field to update.", 400)

    next_type = updates.get("budget_type", existing["budget_type"])
    if next_type == "overall":
        if "category_id" in updates and updates["category_id"] is not None:
            raise SupabaseRestError("VALIDATION_ERROR", "Overall budgets cannot have a category_id.", 400)
        next_category = None
    else:
        next_category = updates.get("category_id", existing["category_id"])
        if next_category is None:
            raise SupabaseRestError("VALIDATION_ERROR", "Category budgets require a valid category_id.", 400)

    next_start = updates.get("start_date", date.fromisoformat(existing["start_date"]))
    next_end = updates.get("end_date", date.fromisoformat(existing["end_date"]))
    if next_end < next_start:
        raise SupabaseRestError("VALIDATION_ERROR", "end_date cannot be earlier than start_date.", 400)

    if next_category is not None:
        _verify_expense_category(user_ctx, next_category)

    _check_overlapping_budget(
        user_ctx,
        category_id=next_category,
        start_date=next_start,
        end_date=next_end,
        exclude_budget_id=valid_id,
    )

    db_payload: dict[str, Any] = {}
    if "budget_type" in updates or "category_id" in updates:
        db_payload["category_id"] = next_category
    if "amount" in updates and updates["amount"] is not None:
        db_payload["amount"] = str(updates["amount"])
    if "period" in updates and updates["period"] is not None:
        db_payload["period"] = updates["period"]
    if "start_date" in updates and updates["start_date"] is not None:
        db_payload["start_date"] = next_start.isoformat()
    if "end_date" in updates and updates["end_date"] is not None:
        db_payload["end_date"] = next_end.isoformat()

    patched = rest_patch(
        "budgets",
        user_ctx["access_token"],
        params={"id": f"eq.{valid_id}", "user_id": f"eq.{user_ctx['id']}"},
        json_body=db_payload,
    )
    if not patched:
        raise SupabaseRestError("NOT_FOUND", "Budget not found.", 404)

    sync_budget_alerts_safe(user_ctx)
    return get_budget_by_id(user_ctx, valid_id)


def delete_budget(user_ctx: dict[str, Any], budget_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid(budget_id, "budget_id")
    deleted = rest_delete(
        "budgets",
        user_ctx["access_token"],
        params={"id": f"eq.{valid_id}", "user_id": f"eq.{user_ctx['id']}"},
    )
    if not deleted:
        raise SupabaseRestError("NOT_FOUND", "Budget not found.", 404)
    from app.services.insights.context_loader import invalidate_user_insights_cache

    invalidate_user_insights_cache(user_ctx["id"])
    return {"deleted_id": valid_id}


def get_budget_progress(user_ctx: dict[str, Any], budget_id: str) -> dict[str, Any]:
    budget = get_budget_by_id(user_ctx, budget_id)
    today_date, _ = _get_today_for_user(user_ctx)
    start_d = date.fromisoformat(budget["start_date"])
    end_d = date.fromisoformat(budget["end_date"])

    # Fetch matching expense transactions inside this budget's scope
    txn_params: list[tuple[str, str]] = [
        ("select", TRANSACTION_SELECT),
        ("user_id", f"eq.{user_ctx['id']}"),
        ("transaction_type", "eq.expense"),
        ("transaction_date", f"gte.{budget['start_date']}"),
        ("transaction_date", f"lte.{budget['end_date']}"),
        ("order", "transaction_date.desc,created_at.desc"),
    ]
    if budget["category_id"]:
        txn_params.append(("category_id", f"eq.{budget['category_id']}"))

    txn_rows, _ = rest_get("transactions", user_ctx["access_token"], params=txn_params, range_header="0-49")
    serialized_txns = [_serialize_transaction(r) for r in txn_rows]

    # Compute daily spending curve up to end_d (or today if current)
    daily_totals: dict[str, Decimal] = {}
    for t in serialized_txns:
        d_str = t["transaction_date"]
        daily_totals[d_str] = daily_totals.get(d_str, ZERO) + _dec(t["amount"])

    budget_limit = _dec(budget["amount"])
    daily_series = []
    running_total = ZERO
    for d_str in sorted(daily_totals.keys()):
        day_amt = daily_totals[d_str].quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        running_total = (running_total + day_amt).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        daily_series.append(
            {
                "date": d_str,
                "label": date.fromisoformat(d_str).strftime("%d %b"),
                "daily_spent": _fmt(day_amt),
                "cumulative_spent": _fmt(running_total),
                "budget_limit": _fmt(budget_limit),
            }
        )

    alerts_rows, _ = rest_get(
        "budget_alerts",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("budget_id", f"eq.{budget['id']}"),
            ("order", "threshold_pct.asc,created_at.desc"),
        ],
    )

    return {
        "budget": budget,
        "daily_trend": daily_series,
        "transactions": serialized_txns,
        "alerts": alerts_rows,
        "as_of": today_date.isoformat(),
    }


def get_budgets_summary(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    period = (query.get("period") or "").strip().lower() or None
    if period and period not in BUDGET_PERIODS:
        raise SupabaseRestError("VALIDATION_ERROR", "Invalid period filter.", 400)

    category_id = _validate_uuid(query.get("category_id"), "category_id")
    start_date = _parse_iso_date(query.get("start_date"), "start_date")
    end_date = _parse_iso_date(query.get("end_date"), "end_date")
    if start_date and end_date and end_date < start_date:
        raise SupabaseRestError("VALIDATION_ERROR", "end_date cannot be earlier than start_date.", 400)

    timeframe_filter = (query.get("timeframe") or "active").strip().lower()
    if start_date or end_date:
        timeframe_filter = (query.get("timeframe") or "all").strip().lower()

    all_budgets, today_date = _fetch_all_budgets_enriched(
        user_ctx,
        period=period,
        category_id=category_id,
        start_date=start_date,
        end_date=end_date,
    )

    scoped = all_budgets if timeframe_filter == "all" else [b for b in all_budgets if b["timeframe"] == timeframe_filter]

    overall_budgets = [b for b in scoped if b["budget_type"] == "overall"]
    category_budgets = [b for b in scoped if b["budget_type"] == "category"]

    overall_limit = sum((b["_amount_dec"] for b in overall_budgets), ZERO).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    allocated_category_limit = sum((b["_amount_dec"] for b in category_budgets), ZERO).quantize(
        TWO_PLACES, rounding=ROUND_HALF_UP
    )

    # Zero double-counting rule:
    # - Overall budget limit defines the top-level cap when present, and its spent_amount reflects all expenses once.
    # - Without an overall budget, non-overlapping category budgets sum safely without overlapping transactions.
    if overall_budgets:
        total_budget = overall_limit
        total_spent = sum((b["_spent_dec"] for b in overall_budgets), ZERO).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    else:
        total_budget = allocated_category_limit
        total_spent = sum((b["_spent_dec"] for b in category_budgets), ZERO).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    remaining = (total_budget - total_spent).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    exceeded_amt = max(ZERO, (total_spent - total_budget).quantize(TWO_PLACES, rounding=ROUND_HALF_UP))
    utilization_pct = _pct(total_spent, total_budget) if total_budget > ZERO else ZERO

    status_counts = {"healthy": 0, "warning": 0, "critical": 0, "exceeded": 0}
    for b in scoped:
        status_counts[b["status"]] = status_counts.get(b["status"], 0) + 1

    # Highest spending category budget + exceeded categories
    sorted_cat_budgets = sorted(category_budgets, key=lambda x: x["_spent_dec"], reverse=True)
    highest_spending_cat = _strip_internal(sorted_cat_budgets[0]) if sorted_cat_budgets else None
    exceeded_categories = [_strip_internal(b) for b in sorted_cat_budgets if b["status"] == "exceeded"]

    spending_by_category = [
        {
            "budget_id": b["id"],
            "category_id": b["category_id"],
            "name": b["category"]["name"],
            "icon": b["category"]["icon"],
            "color": b["category"]["color"],
            "budget_amount": b["amount"],
            "spent_amount": b["spent_amount"],
            "remaining_amount": b["remaining_amount"],
            "utilization_pct": b["utilization_pct"],
            "status": b["status"],
            "transaction_count": b["transaction_count"],
        }
        for b in sorted_cat_budgets
    ]

    # Monthly Budget vs Actual & Utilization Over Time (last 6 months up to today's month)
    cur_start, _ = _month_bounds(today_date.year, today_date.month)
    six_y, six_m = _subtract_months(today_date.year, today_date.month, 5)
    window_start = date(six_y, six_m, 1)
    _, cur_month_end = _month_bounds(today_date.year, today_date.month)

    ts_rows = rest_rpc(
        "analytics_time_series",
        user_ctx["access_token"],
        params={
            "p_start_date": window_start.isoformat(),
            "p_end_date": cur_month_end.isoformat(),
            "p_granularity": "monthly",
        },
    )
    actual_by_month = {str(r["bucket_start"]): _dec(r.get("expenses")) for r in ts_rows}

    monthly_series = []
    for offset in range(5, -1, -1):
        my, mm = _subtract_months(today_date.year, today_date.month, offset)
        m_start, m_end = _month_bounds(my, mm)
        m_key = m_start.isoformat()

        # Find budgets overlapping this month
        m_overall = [
            b
            for b in all_budgets
            if b["budget_type"] == "overall"
            and date.fromisoformat(b["start_date"]) <= m_end
            and date.fromisoformat(b["end_date"]) >= m_start
        ]
        m_cats = [
            b
            for b in all_budgets
            if b["budget_type"] == "category"
            and date.fromisoformat(b["start_date"]) <= m_end
            and date.fromisoformat(b["end_date"]) >= m_start
        ]
        if m_overall:
            m_budget_amt = sum((b["_amount_dec"] for b in m_overall), ZERO).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        else:
            m_budget_amt = sum((b["_amount_dec"] for b in m_cats), ZERO).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

        m_actual = actual_by_month.get(m_key, ZERO)
        m_util = _pct(m_actual, m_budget_amt) if m_budget_amt > ZERO else ZERO
        monthly_series.append(
            {
                "month": m_key,
                "label": m_start.strftime("%b %Y"),
                "budget_amount": _fmt(m_budget_amt),
                "actual_spent": _fmt(m_actual),
                "utilization_pct": _fmt(m_util),
            }
        )

    cur_month_entry = monthly_series[-1]
    prev_month_entry = monthly_series[-2]
    cur_m_spent = _dec(cur_month_entry["actual_spent"])
    prev_m_spent = _dec(prev_month_entry["actual_spent"])
    spent_chg = _pct_change(cur_m_spent, prev_m_spent)

    alerts_prefs = get_budget_alert_preferences(user_ctx)
    unread_alerts, _ = rest_get(
        "budget_alerts",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("is_read", "eq.false"),
            ("select", "id"),
        ],
    )

    return {
        "as_of": today_date.isoformat(),
        "total_budget": _fmt(total_budget),
        "overall_budget_limit": _fmt(overall_limit),
        "allocated_category_budget": _fmt(allocated_category_limit),
        "total_spent": _fmt(total_spent),
        "remaining_amount": _fmt(remaining),
        "exceeded_amount": _fmt(exceeded_amt),
        "utilization_percentage": _fmt(utilization_pct),
        "overall_status": compute_budget_status(utilization_pct) if total_budget > ZERO else "healthy",
        "active_budgets_count": sum(1 for b in all_budgets if b["is_active"]),
        "scoped_budgets_count": len(scoped),
        "total_budgets_count": len(all_budgets),
        "exceeded_budgets_count": status_counts["exceeded"],
        "critical_budgets_count": status_counts["critical"],
        "warning_budgets_count": status_counts["warning"],
        "healthy_budgets_count": status_counts["healthy"],
        "unread_alerts_count": len(unread_alerts),
        "budget_alerts_enabled": alerts_prefs["budget_alerts_enabled"],
        "highest_spending_category": highest_spending_cat,
        "exceeded_categories": exceeded_categories,
        "spending_by_category": spending_by_category,
        "monthly_budget_vs_actual": monthly_series,
        "utilization_over_time": [
            {"month": m["month"], "label": m["label"], "utilization_pct": m["utilization_pct"]}
            for m in monthly_series
        ],
        "previous_period_comparison": {
            "current_label": cur_month_entry["label"],
            "previous_label": prev_month_entry["label"],
            "current_spent": cur_month_entry["actual_spent"],
            "previous_spent": prev_month_entry["actual_spent"],
            "spent_change_pct": float(spent_chg) if spent_chg is not None else None,
            "current_budget": cur_month_entry["budget_amount"],
            "previous_budget": prev_month_entry["budget_amount"],
        },
    }


def list_budget_alerts(user_ctx: dict[str, Any], query: dict[str, str]) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        page = max(1, int(query.get("page", 1)))
        per_page = int(query.get("per_page", 20))
    except (TypeError, ValueError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", "Pagination parameters must be integers.", 400) from exc

    if per_page < 1 or per_page > 100:
        raise SupabaseRestError("VALIDATION_ERROR", "per_page must be between 1 and 100.", 400)

    # Sync once when alerts are requested if desired; avoids duplicates due to unique constraint
    sync_budget_alerts_safe(user_ctx)

    unread_only = (query.get("unread_only") or "").strip().lower() == "true"
    params: list[tuple[str, str]] = [
        ("select", "*"),
        ("user_id", f"eq.{user_ctx['id']}"),
        ("order", "is_read.asc,created_at.desc"),
    ]
    if unread_only:
        params.append(("is_read", "eq.false"))

    offset = (page - 1) * per_page
    range_header = f"{offset}-{offset + per_page - 1}"
    rows, total = rest_get(
        "budget_alerts",
        user_ctx["access_token"],
        params=params,
        range_header=range_header,
        count_exact=True,
    )

    unread_rows, unread_total = rest_get(
        "budget_alerts",
        user_ctx["access_token"],
        params=[("user_id", f"eq.{user_ctx['id']}"), ("is_read", "eq.false"), ("select", "id")],
        range_header="0-0",
        count_exact=True,
    )

    prefs = get_budget_alert_preferences(user_ctx)
    total_count = total if total is not None else len(rows)
    total_pages = max(1, math.ceil(total_count / per_page)) if total_count > 0 else 1

    data = {
        "alerts": rows,
        "unread_count": unread_total if unread_total is not None else len(unread_rows),
        "budget_alerts_enabled": prefs["budget_alerts_enabled"],
    }
    meta = {
        "page": page,
        "per_page": per_page,
        "total": total_count,
        "total_pages": total_pages,
    }
    return data, meta


def mark_budget_alert_read(user_ctx: dict[str, Any], alert_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid(alert_id, "alert_id")
    patched = rest_patch(
        "budget_alerts",
        user_ctx["access_token"],
        params={"id": f"eq.{valid_id}", "user_id": f"eq.{user_ctx['id']}"},
        json_body={
            "is_read": True,
            "read_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    if not patched:
        raise SupabaseRestError("NOT_FOUND", "Budget alert not found.", 404)
    return patched[0]


def mark_all_budget_alerts_read(user_ctx: dict[str, Any]) -> dict[str, Any]:
    patched = rest_patch(
        "budget_alerts",
        user_ctx["access_token"],
        params={"user_id": f"eq.{user_ctx['id']}", "is_read": "eq.false"},
        json_body={
            "is_read": True,
            "read_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return {"marked_read_count": len(patched)}
