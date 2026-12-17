from datetime import date, timedelta
from threading import RLock
import time
from typing import Any
from app.services.analytics_service import (
    _dec,
    _fetch_category_breakdown,
    _fetch_channel_breakdown,
    _fetch_payment_method_breakdown,
    _fetch_totals,
    _month_bounds,
    _public_date_range,
    _subtract_months,
    resolve_date_range,
)
from app.services.budget_service import list_budgets
from app.services.recurring_service import list_recurring_transactions
from app.utils.supabase_rest import SupabaseRestError, rest_get, rest_rpc

CACHE_TTL_SECONDS = 120
_LOCK = RLock()
_USER_VERSIONS: dict[str, int] = {}
_CACHE: dict[tuple[str, int, str, str, str], tuple[float, Any]] = {}


def get_user_cache_version(user_id: str) -> int:
    with _LOCK:
        return _USER_VERSIONS.get(str(user_id), 0)


def invalidate_user_insights_cache(user_id: str) -> None:
    """Invalidate cached insight computations cleanly after transaction/budget/recurring changes."""
    uid = str(user_id)
    with _LOCK:
        _USER_VERSIONS[uid] = _USER_VERSIONS.get(uid, 0) + 1
        stale = [k for k in _CACHE if k[0] == uid]
        for k in stale:
            _CACHE.pop(k, None)


def get_cached_result(user_id: str, scope: str, start_date: str, end_date: str) -> Any | None:
    uid = str(user_id)
    with _LOCK:
        ver = _USER_VERSIONS.get(uid, 0)
        entry = _CACHE.get((uid, ver, scope, start_date, end_date))
        if not entry:
            return None
        expires_at, payload = entry
        if time.monotonic() > expires_at:
            _CACHE.pop((uid, ver, scope, start_date, end_date), None)
            return None
        return payload


def set_cached_result(user_id: str, scope: str, start_date: str, end_date: str, payload: Any) -> None:
    uid = str(user_id)
    with _LOCK:
        ver = _USER_VERSIONS.get(uid, 0)
        _CACHE[(uid, ver, scope, start_date, end_date)] = (time.monotonic() + CACHE_TTL_SECONDS, payload)


def load_financial_context(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    """
    Assemble a single shared financial analysis context reusing Phase 5 analytics RPCs,
    Phase 6 budgets, Phase 7 recurring schedules, and bounded historical expenses.
    Strictly isolated to authenticated user via JWT.
    """
    dr = resolve_date_range(user_ctx, query)
    token = user_ctx["access_token"]
    uid = user_ctx["id"]

    start_d: date = dr["_start_obj"]
    end_d: date = dr["_end_obj"]
    comp_start_d: date = dr["_comp_start_obj"]

    curr_totals = _fetch_totals(token, dr["start_date"], dr["end_date"])
    prev_totals = _fetch_totals(token, dr["comparison_start_date"], dr["comparison_end_date"])

    curr_exp_cats, _, _ = _fetch_category_breakdown(token, dr["start_date"], dr["end_date"], "expense")
    prev_exp_cats, _, _ = _fetch_category_breakdown(token, dr["comparison_start_date"], dr["comparison_end_date"], "expense")
    pm_data = _fetch_payment_method_breakdown(token, dr["start_date"], dr["end_date"])
    channel_data = _fetch_channel_breakdown(token, dr["start_date"], dr["end_date"])

    # 6-month trailing window for savings consistency, weekly spike detection & 3-month category averages
    six_y, six_m = _subtract_months(end_d.year, end_d.month, 5)
    six_months_start = date(six_y, six_m, 1)
    hist_start_d = min(comp_start_d, end_d - timedelta(days=90), six_months_start)

    monthly_series = rest_rpc(
        "analytics_time_series",
        token,
        params={
            "p_start_date": six_months_start.isoformat(),
            "p_end_date": end_d.isoformat(),
            "p_granularity": "monthly",
        },
    )
    weekly_series = rest_rpc(
        "analytics_time_series",
        token,
        params={
            "p_start_date": (end_d - timedelta(days=84)).isoformat(),
            "p_end_date": end_d.isoformat(),
            "p_granularity": "weekly",
        },
    )

    # Bounded historical expense fetch (at most 1000 recent expenses) via covering index
    hist_expenses_raw, _ = rest_get(
        "transactions",
        token,
        params=[
            (
                "select",
                "id,category_id,recurring_transaction_id,title,amount,transaction_date,payment_method,transaction_channel",
            ),
            ("user_id", f"eq.{uid}"),
            ("transaction_type", "eq.expense"),
            ("transaction_date", f"gte.{hist_start_d.isoformat()}"),
            ("transaction_date", f"lte.{end_d.isoformat()}"),
            ("order", "transaction_date.desc,created_at.desc"),
        ],
        range_header="0-999",
    )

    categories_rows, _ = rest_get(
        "categories",
        token,
        params=[("select", "id,name,icon,color,type"), ("or", f"(is_default.eq.true,user_id.eq.{uid})")],
    )
    cat_name_map = {str(c["id"]): c for c in categories_rows}

    hist_expenses = []
    for row in hist_expenses_raw:
        cid = str(row["category_id"])
        cat_info = cat_name_map.get(cid, {})
        hist_expenses.append(
            {
                "id": row["id"],
                "category_id": cid,
                "category_name": cat_info.get("name") or "Other",
                "category_color": cat_info.get("color") or "#64748B",
                "recurring_transaction_id": row.get("recurring_transaction_id"),
                "title": row["title"],
                "amount": _dec(row["amount"]),
                "transaction_date": date.fromisoformat(str(row["transaction_date"])),
                "payment_method": row["payment_method"],
                "transaction_channel": row["transaction_channel"],
            }
        )

    period_expenses = [t for t in hist_expenses if start_d <= t["transaction_date"] <= end_d]

    budgets: list[dict[str, Any]] = []
    try:
        budgets, _ = list_budgets(user_ctx, {"timeframe": "all", "per_page": "100"})
    except SupabaseRestError:
        budgets = []

    recurring_schedules: list[dict[str, Any]] = []
    try:
        recurring_schedules, _ = list_recurring_transactions(user_ctx, {"per_page": "100"})
    except SupabaseRestError:
        recurring_schedules = []

    return {
        "user_ctx": user_ctx,
        "date_range": _public_date_range(dr),
        "dr_raw": dr,
        "start_d": start_d,
        "end_d": end_d,
        "comp_start_d": comp_start_d,
        "comp_end_d": dr["_comp_end_obj"],
        "curr_totals": curr_totals,
        "prev_totals": prev_totals,
        "curr_exp_cats": curr_exp_cats,
        "prev_exp_cats": prev_exp_cats,
        "pm_data": pm_data,
        "channel_data": channel_data,
        "monthly_series": monthly_series or [],
        "weekly_series": weekly_series or [],
        "hist_expenses": hist_expenses,
        "period_expenses": period_expenses,
        "cat_map": cat_name_map,
        "budgets": budgets,
        "recurring_schedules": recurring_schedules,
    }
