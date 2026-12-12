import calendar
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import logging
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.services.analytics_service import TWO_PLACES, ZERO, _dec, _fmt, _pct, _subtract_months
from app.services.budget_service import list_budgets
from app.services.recurring_service import get_upcoming_recurring, list_recurring_transactions
from app.services.transaction_service import TRANSACTION_SELECT, _serialize_transaction
from app.utils.constants import PAYMENT_METHODS, TRANSACTION_CHANNELS
from app.utils.supabase_rest import SupabaseRestError, rest_get

logger = logging.getLogger("fintrace.reports.data")

PAYMENT_METHOD_LABELS = {
    "upi": "UPI",
    "cash": "Cash",
    "debit_card": "Debit Card",
    "credit_card": "Credit Card",
    "net_banking": "Net Banking",
    "bank_transfer": "Bank Transfer",
    "other": "Other",
}

REPORT_TYPE_TITLES = {
    "complete": "Complete Financial Report",
    "expense": "Expense Report",
    "income": "Income Report",
    "budget": "Budget Performance Report",
    "recurring": "Recurring Transactions Report",
}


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


def get_user_report_context(user_ctx: dict[str, Any]) -> dict[str, Any]:
    """Fetch user profile context cleanly with safe fallbacks."""
    profile = {"full_name": "", "email": user_ctx.get("email", ""), "currency": "INR", "timezone": "Asia/Kolkata"}
    try:
        rows, _ = rest_get(
            "profiles",
            user_ctx["access_token"],
            params=[("id", f"eq.{user_ctx['id']}"), ("select", "full_name,email,currency,timezone")],
        )
        if rows:
            profile.update({k: v for k, v in rows[0].items() if v is not None})
    except SupabaseRestError as exc:
        if exc.status_code in (401, 403):
            raise
        logger.warning("Unable to load user profile for report header: %s", exc.code)
    return profile


def resolve_report_period(
    period_preset: str,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    tz_name: str = "Asia/Kolkata",
) -> tuple[date, date]:
    today = _today_in_tz(tz_name)
    if period_preset == "custom" or (start_date is not None and end_date is not None):
        if start_date is None or end_date is None:
            raise SupabaseRestError("VALIDATION_ERROR", "Both start_date and end_date are required.", 400)
        if end_date < start_date:
            raise SupabaseRestError("VALIDATION_ERROR", "end_date cannot be earlier than start_date.", 400)
        return start_date, end_date

    if period_preset == "daily":
        return today, today
    if period_preset == "weekly":
        return today - timedelta(days=today.weekday()), today
    if period_preset == "monthly":
        return today.replace(day=1), today
    if period_preset == "quarterly":
        q_start_m = ((today.month - 1) // 3) * 3 + 1
        return date(today.year, q_start_m, 1), today
    if period_preset == "half_yearly":
        sy, sm = _subtract_months(today.year, today.month, 5)
        return date(sy, sm, 1), today
    if period_preset == "yearly":
        return date(today.year, 1, 1), today
    return today.replace(day=1), today


def _fetch_filtered_transactions_streamed(
    user_ctx: dict[str, Any],
    *,
    start_date: date,
    end_date: date,
    transaction_type: str | None = None,
    category_id: str | None = None,
    payment_method: str | None = None,
    transaction_channel: str | None = None,
    min_amount: Decimal | None = None,
    max_amount: Decimal | None = None,
    max_rows: int = 10000,
) -> list[dict[str, Any]]:
    """Fetch server-side filtered transactions in bounded paginated batches."""
    base_params: list[tuple[str, str]] = [
        ("select", TRANSACTION_SELECT),
        ("user_id", f"eq.{user_ctx['id']}"),
        ("transaction_date", f"gte.{start_date.isoformat()}"),
        ("transaction_date", f"lte.{end_date.isoformat()}"),
        ("order", "transaction_date.desc,created_at.desc"),
    ]
    if transaction_type:
        base_params.append(("transaction_type", f"eq.{transaction_type}"))
    if category_id:
        base_params.append(("category_id", f"eq.{category_id}"))
    if payment_method:
        base_params.append(("payment_method", f"eq.{payment_method}"))
    if transaction_channel:
        base_params.append(("transaction_channel", f"eq.{transaction_channel}"))
    if min_amount is not None:
        base_params.append(("amount", f"gte.{min_amount:.2f}"))
    if max_amount is not None:
        base_params.append(("amount", f"lte.{max_amount:.2f}"))

    batch_size = 500
    offset = 0
    collected: list[dict[str, Any]] = []
    while len(collected) < max_rows:
        rows, _ = rest_get(
            "transactions",
            user_ctx["access_token"],
            params=base_params,
            range_header=f"{offset}-{offset + batch_size - 1}",
        )
        if not rows:
            break
        for r in rows:
            collected.append(_serialize_transaction(r))
            if len(collected) >= max_rows:
                break
        if len(rows) < batch_size:
            break
        offset += batch_size
    return collected


def build_report_dataset(
    user_ctx: dict[str, Any],
    *,
    report_type: str,
    period_preset: str,
    start_date: date | None = None,
    end_date: date | None = None,
    transaction_type: str | None = None,
    category_id: str | None = None,
    payment_method: str | None = None,
    transaction_channel: str | None = None,
    min_amount: Decimal | None = None,
    max_amount: Decimal | None = None,
) -> dict[str, Any]:
    profile = get_user_report_context(user_ctx)
    tz_name = profile.get("timezone") or "Asia/Kolkata"
    resolved_start, resolved_end = resolve_report_period(
        period_preset,
        start_date=start_date,
        end_date=end_date,
        tz_name=tz_name,
    )

    eff_txn_type = transaction_type
    if report_type == "expense":
        eff_txn_type = "expense"
    elif report_type == "income":
        eff_txn_type = "income"

    transactions: list[dict[str, Any]] = []
    if report_type in ("complete", "expense", "income"):
        transactions = _fetch_filtered_transactions_streamed(
            user_ctx,
            start_date=resolved_start,
            end_date=resolved_end,
            transaction_type=eff_txn_type,
            category_id=category_id,
            payment_method=payment_method,
            transaction_channel=transaction_channel,
            min_amount=min_amount,
            max_amount=max_amount,
        )

    # Aggregate filtered transactions cleanly using Python Decimal
    total_income = ZERO
    total_expenses = ZERO
    income_count = 0
    expense_count = 0
    highest_expense: dict[str, Any] | None = None
    highest_income: dict[str, Any] | None = None

    exp_cat_agg: dict[str, dict[str, Any]] = {}
    inc_cat_agg: dict[str, dict[str, Any]] = {}
    pm_agg: dict[str, dict[str, Any]] = {
        pm: {
            "payment_method": pm,
            "label": PAYMENT_METHOD_LABELS.get(pm, pm),
            "income": ZERO,
            "expenses": ZERO,
            "total_volume": ZERO,
            "count": 0,
        }
        for pm in PAYMENT_METHODS
    }
    ch_agg: dict[str, dict[str, Any]] = {
        ch: {
            "channel": ch,
            "label": "Online" if ch == "online" else "Offline",
            "income": ZERO,
            "expenses": ZERO,
            "total_volume": ZERO,
            "count": 0,
        }
        for ch in TRANSACTION_CHANNELS
    }
    daily_grid = (resolved_end - resolved_start).days <= 45
    trend_agg: dict[str, dict[str, Any]] = {}

    for t in transactions:
        amt = _dec(t["amount"])
        is_inc = t["transaction_type"] == "income"
        cat = t.get("category") or {}
        cat_key = str(t.get("category_id") or "other")
        cat_name = cat.get("name") or "Other"
        cat_color = cat.get("color") or "#64748B"

        if is_inc:
            total_income += amt
            income_count += 1
            if highest_income is None or amt > _dec(highest_income["amount"]):
                highest_income = {"id": t["id"], "title": t["title"], "amount": _fmt(amt), "date": t["transaction_date"]}
            bucket_map = inc_cat_agg
        else:
            total_expenses += amt
            expense_count += 1
            if highest_expense is None or amt > _dec(highest_expense["amount"]):
                highest_expense = {"id": t["id"], "title": t["title"], "amount": _fmt(amt), "date": t["transaction_date"]}
            bucket_map = exp_cat_agg

        if cat_key not in bucket_map:
            bucket_map[cat_key] = {
                "category_id": cat_key,
                "name": cat_name,
                "color": cat_color,
                "amount": ZERO,
                "count": 0,
            }
        bucket_map[cat_key]["amount"] += amt
        bucket_map[cat_key]["count"] += 1

        pm = t.get("payment_method") or "other"
        if pm in pm_agg:
            if is_inc:
                pm_agg[pm]["income"] += amt
            else:
                pm_agg[pm]["expenses"] += amt
            pm_agg[pm]["total_volume"] += amt
            pm_agg[pm]["count"] += 1

        ch = t.get("transaction_channel") or "online"
        if ch in ch_agg:
            if is_inc:
                ch_agg[ch]["income"] += amt
            else:
                ch_agg[ch]["expenses"] += amt
            ch_agg[ch]["total_volume"] += amt
            ch_agg[ch]["count"] += 1

        d_str = str(t["transaction_date"])
        t_key = d_str if daily_grid else f"{d_str[:7]}-01"
        if t_key not in trend_agg:
            d_obj = date.fromisoformat(t_key)
            trend_agg[t_key] = {
                "bucket": t_key,
                "label": d_obj.strftime("%d %b") if daily_grid else d_obj.strftime("%b %Y"),
                "income": ZERO,
                "expenses": ZERO,
            }
        if is_inc:
            trend_agg[t_key]["income"] += amt
        else:
            trend_agg[t_key]["expenses"] += amt

    net_balance = (total_income - total_expenses).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    savings = net_balance
    savings_rate = _pct(savings, total_income)
    avg_expense = (total_expenses / Decimal(expense_count)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP) if expense_count > 0 else ZERO
    avg_income = (total_income / Decimal(income_count)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP) if income_count > 0 else ZERO

    expense_breakdown = [
        {
            "category_id": item["category_id"],
            "name": item["name"],
            "color": item["color"],
            "amount": _fmt(item["amount"]),
            "percentage": _fmt(_pct(item["amount"], total_expenses)),
            "transaction_count": item["count"],
        }
        for item in sorted(exp_cat_agg.values(), key=lambda x: x["amount"], reverse=True)
    ]

    income_breakdown = [
        {
            "category_id": item["category_id"],
            "name": item["name"],
            "color": item["color"],
            "amount": _fmt(item["amount"]),
            "percentage": _fmt(_pct(item["amount"], total_income)),
            "transaction_count": item["count"],
        }
        for item in sorted(inc_cat_agg.values(), key=lambda x: x["amount"], reverse=True)
    ]

    pm_breakdown = [
        {
            "payment_method": row["payment_method"],
            "label": row["label"],
            "income": _fmt(row["income"]),
            "expenses": _fmt(row["expenses"]),
            "total_volume": _fmt(row["total_volume"]),
            "transaction_count": row["count"],
        }
        for row in sorted(pm_agg.values(), key=lambda x: x["total_volume"], reverse=True)
    ]

    channel_breakdown = {
        ch: {
            "channel": ch,
            "label": row["label"],
            "income": _fmt(row["income"]),
            "expenses": _fmt(row["expenses"]),
            "total_volume": _fmt(row["total_volume"]),
            "expense_percentage": _fmt(_pct(row["expenses"], total_expenses)),
            "transaction_count": row["count"],
        }
        for ch, row in ch_agg.items()
    }

    trend_series = [
        {
            "bucket": k,
            "label": v["label"],
            "income": _fmt(v["income"]),
            "expenses": _fmt(v["expenses"]),
            "savings": _fmt((v["income"] - v["expenses"]).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)),
        }
        for k, v in sorted(trend_agg.items())
    ]

    # Budget Performance Section (only for 'complete' or 'budget')
    budget_performance: dict[str, Any] = {
        "included": False,
        "budgets": [],
        "total_allocated": "0.00",
        "total_spent": "0.00",
        "total_remaining": "0.00",
        "exceeded_count": 0,
    }
    if report_type in ("complete", "budget"):
        b_query: dict[str, str] = {
            "start_date": resolved_start.isoformat(),
            "end_date": resolved_end.isoformat(),
            "timeframe": "all",
            "per_page": "100",
        }
        if category_id:
            b_query["category_id"] = category_id
        b_items, _ = list_budgets(user_ctx, b_query)

        overall_b = [b for b in b_items if b["budget_type"] == "overall"]
        cat_b = [b for b in b_items if b["budget_type"] == "category"]
        if overall_b:
            alloc_dec = sum((_dec(b["amount"]) for b in overall_b), ZERO)
            spent_dec = sum((_dec(b["spent_amount"]) for b in overall_b), ZERO)
        else:
            alloc_dec = sum((_dec(b["amount"]) for b in cat_b), ZERO)
            spent_dec = sum((_dec(b["spent_amount"]) for b in cat_b), ZERO)
        rem_dec = (alloc_dec - spent_dec).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

        budget_performance = {
            "included": True,
            "budgets": b_items,
            "total_allocated": _fmt(alloc_dec),
            "total_spent": _fmt(spent_dec),
            "total_remaining": _fmt(rem_dec),
            "utilization_pct": _fmt(_pct(spent_dec, alloc_dec)),
            "exceeded_count": sum(1 for b in b_items if b["status"] == "exceeded"),
        }

    # Recurring Transactions Section (only for 'complete' or 'recurring')
    recurring_section: dict[str, Any] = {
        "included": False,
        "schedules": [],
        "upcoming": [],
        "occurrences": [],
        "summary": {},
        "occurrence_counts": {"generated": 0, "pending": 0, "skipped": 0, "failed": 0},
    }
    if report_type in ("complete", "recurring"):
        r_query: dict[str, str] = {"per_page": "100"}
        if eff_txn_type:
            r_query["transaction_type"] = eff_txn_type
        r_items, r_meta = list_recurring_transactions(user_ctx, r_query)
        up_data = get_upcoming_recurring(user_ctx, {"days": "45"})
        occ_rows, _ = rest_get(
            "recurring_occurrences",
            user_ctx["access_token"],
            params=[
                ("user_id", f"eq.{user_ctx['id']}"),
                ("scheduled_date", f"gte.{resolved_start.isoformat()}"),
                ("scheduled_date", f"lte.{resolved_end.isoformat()}"),
                ("order", "scheduled_date.desc"),
            ],
            range_header="0-199",
        )
        occ_counts = {"generated": 0, "pending": 0, "skipped": 0, "failed": 0}
        for o in occ_rows:
            st = o.get("status")
            if st in occ_counts:
                occ_counts[st] += 1

        recurring_section = {
            "included": True,
            "schedules": r_items,
            "upcoming": [
                *(up_data.get("pending_confirmations") or []),
                *(up_data.get("upcoming") or []),
            ],
            "occurrences": occ_rows,
            "summary": r_meta.get("summary") or {},
            "occurrence_counts": occ_counts,
        }

    row_count = len(transactions)
    if report_type == "budget":
        row_count = len(budget_performance["budgets"])
    elif report_type == "recurring":
        row_count = len(recurring_section["schedules"])

    return {
        "report_type": report_type,
        "report_title": REPORT_TYPE_TITLES.get(report_type, "Financial Report"),
        "period_preset": period_preset,
        "period_start": resolved_start.isoformat(),
        "period_end": resolved_end.isoformat(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "user": {
            "id": user_ctx["id"],
            "name": (profile.get("full_name") or "").strip() or (profile.get("email") or "").split("@")[0] or "Fintrace User",
            "email": profile.get("email") or user_ctx.get("email") or "",
            "currency": profile.get("currency") or "INR",
            "timezone": tz_name,
        },
        "filters": {
            "transaction_type": eff_txn_type,
            "category_id": category_id,
            "payment_method": payment_method,
            "transaction_channel": transaction_channel,
            "min_amount": _fmt(min_amount) if min_amount is not None else None,
            "max_amount": _fmt(max_amount) if max_amount is not None else None,
        },
        "summary": {
            "total_income": _fmt(total_income),
            "total_expenses": _fmt(total_expenses),
            "net_balance": _fmt(net_balance),
            "savings": _fmt(savings),
            "savings_rate": _fmt(savings_rate),
            "transaction_count": len(transactions),
            "income_count": income_count,
            "expense_count": expense_count,
            "highest_expense": highest_expense,
            "average_expense": _fmt(avg_expense),
            "highest_income": highest_income,
            "average_income": _fmt(avg_income),
            "row_count": row_count,
        },
        "transactions": transactions,
        "expense_breakdown": expense_breakdown,
        "income_breakdown": income_breakdown,
        "payment_method_breakdown": pm_breakdown,
        "channel_breakdown": channel_breakdown,
        "trend_series": trend_series,
        "budget_performance": budget_performance,
        "recurring": recurring_section,
    }
