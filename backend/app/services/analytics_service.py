import calendar
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import logging
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.utils.constants import PAYMENT_METHODS, TRANSACTION_CHANNELS
from app.utils.supabase_rest import SupabaseRestError, rest_get, rest_rpc

logger = logging.getLogger("fintrace.analytics")

TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")
HUNDRED = Decimal("100")

VALID_PERIODS = (
    "this_week",
    "this_month",
    "last_month",
    "last_3_months",
    "last_6_months",
    "this_year",
    "last_year",
    "custom",
)

VALID_GRANULARITIES = ("daily", "weekly", "monthly", "yearly")

PAYMENT_METHOD_LABELS = {
    "upi": "UPI",
    "cash": "Cash",
    "debit_card": "Debit Card",
    "credit_card": "Credit Card",
    "net_banking": "Net Banking",
    "bank_transfer": "Bank Transfer",
    "other": "Other",
}

PERIOD_LABELS = {
    "this_week": "This Week",
    "this_month": "This Month",
    "last_month": "Last Month",
    "last_3_months": "Last 3 Months",
    "last_6_months": "Last 6 Months",
    "this_year": "This Year",
    "last_year": "Last Year",
    "custom": "Custom Range",
}


def _dec(value: Any) -> Decimal:
    if value is None or value == "":
        return ZERO
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _fmt(value: Decimal) -> str:
    return f"{value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP):.2f}"


def _pct(numerator: Decimal, denominator: Decimal) -> Decimal:
    if denominator <= ZERO:
        return ZERO
    return ((numerator / denominator) * HUNDRED).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _pct_change(current: Decimal, previous: Decimal) -> Decimal | None:
    if previous == ZERO:
        return None
    return (((current - previous) / abs(previous)) * HUNDRED).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _subtract_months(year: int, month: int, count: int) -> tuple[int, int]:
    total_months = year * 12 + (month - 1) - count
    return total_months // 12, (total_months % 12) + 1


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def _get_user_timezone(user_ctx: dict[str, Any]) -> str:
    try:
        rows, _ = rest_get(
            "profiles",
            user_ctx["access_token"],
            params=[("id", f"eq.{user_ctx['id']}"), ("select", "timezone")],
        )
        if rows and rows[0].get("timezone"):
            return str(rows[0]["timezone"])
    except SupabaseRestError as exc:
        if exc.status_code in (401, 403):
            raise
        logger.warning("Unable to fetch user timezone; defaulting to Asia/Kolkata")
    return "Asia/Kolkata"


def _get_today_for_user(user_ctx: dict[str, Any]) -> tuple[date, str]:
    tz_name = _get_user_timezone(user_ctx)
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        try:
            tz_name = "Asia/Kolkata"
            tz = ZoneInfo(tz_name)
        except ZoneInfoNotFoundError:
            # Windows fallback if tzdata package is not installed: fixed IST (+05:30)
            tz_name = "Asia/Kolkata"
            tz = timezone(timedelta(hours=5, minutes=30))
    return datetime.now(tz).date(), tz_name


def _parse_iso_date(raw: str | None, field_name: str) -> date | None:
    if raw is None or not str(raw).strip():
        return None
    try:
        return date.fromisoformat(str(raw).strip())
    except ValueError as exc:
        raise SupabaseRestError(
            "VALIDATION_ERROR",
            f"Invalid {field_name}; expected YYYY-MM-DD.",
            400,
        ) from exc


def _compute_comparison_window(period: str, start_date: date, end_date: date) -> tuple[date, date, str]:
    if period == "this_month":
        py, pm = _subtract_months(start_date.year, start_date.month, 1)
        p_start, p_end = _month_bounds(py, pm)
        return p_start, p_end, f"vs {p_start.strftime('%b %Y')}"

    if period == "last_month":
        py, pm = _subtract_months(start_date.year, start_date.month, 1)
        p_start, p_end = _month_bounds(py, pm)
        return p_start, p_end, f"vs {p_start.strftime('%b %Y')}"

    if period in ("this_year", "last_year"):
        prev_year = start_date.year - 1
        try:
            p_end = end_date.replace(year=prev_year)
        except ValueError:
            p_end = date(prev_year, 2, 28)
        return date(prev_year, 1, 1), p_end, f"vs {prev_year}"

    span_days = (end_date - start_date).days + 1
    comp_end = start_date - timedelta(days=1)
    comp_start = comp_end - timedelta(days=span_days - 1)
    return comp_start, comp_end, "vs previous period"


def resolve_date_range(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    today, tz_name = _get_today_for_user(user_ctx)
    raw_period = (query.get("period") or "").strip().lower()
    raw_start = query.get("start_date")
    raw_end = query.get("end_date")

    start_param = _parse_iso_date(raw_start, "start_date")
    end_param = _parse_iso_date(raw_end, "end_date")

    if raw_period and raw_period not in VALID_PERIODS:
        raise SupabaseRestError(
            "VALIDATION_ERROR",
            f"Unsupported period '{raw_period}'. Allowed values: {', '.join(VALID_PERIODS)}.",
            400,
        )

    # Explicit start/end or explicit custom period
    if raw_period == "custom" or start_param is not None or end_param is not None:
        if start_param is None or end_param is None:
            raise SupabaseRestError(
                "VALIDATION_ERROR",
                "Both start_date and end_date are required for a custom date range.",
                400,
            )
        if end_param < start_param:
            raise SupabaseRestError(
                "VALIDATION_ERROR",
                "end_date cannot be earlier than start_date.",
                400,
            )
        if start_param > today or end_param > today:
            raise SupabaseRestError(
                "VALIDATION_ERROR",
                "Date range cannot extend into future dates.",
                400,
            )
        period = raw_period or "custom"
        start_date, end_date = start_param, end_param
    else:
        period = raw_period or "this_month"
        if period == "this_week":
            start_date = today - timedelta(days=today.weekday())
            end_date = today
        elif period == "this_month":
            start_date = today.replace(day=1)
            end_date = today
        elif period == "last_month":
            py, pm = _subtract_months(today.year, today.month, 1)
            start_date, end_date = _month_bounds(py, pm)
        elif period == "last_3_months":
            py, pm = _subtract_months(today.year, today.month, 2)
            start_date = date(py, pm, 1)
            end_date = today
        elif period == "last_6_months":
            py, pm = _subtract_months(today.year, today.month, 5)
            start_date = date(py, pm, 1)
            end_date = today
        elif period == "this_year":
            start_date = date(today.year, 1, 1)
            end_date = today
        elif period == "last_year":
            start_date = date(today.year - 1, 1, 1)
            end_date = date(today.year - 1, 12, 31)
        else:
            start_date = today.replace(day=1)
            end_date = today

    comp_start, comp_end, comp_label = _compute_comparison_window(period, start_date, end_date)
    return {
        "period": period,
        "label": PERIOD_LABELS.get(period, "Custom Range"),
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "today": today.isoformat(),
        "timezone": tz_name,
        "comparison_start_date": comp_start.isoformat(),
        "comparison_end_date": comp_end.isoformat(),
        "comparison_label": comp_label,
        "_start_obj": start_date,
        "_end_obj": end_date,
        "_comp_start_obj": comp_start,
        "_comp_end_obj": comp_end,
    }


def _public_date_range(dr: dict[str, Any]) -> dict[str, Any]:
    return {
        "period": dr["period"],
        "label": dr["label"],
        "start_date": dr["start_date"],
        "end_date": dr["end_date"],
        "timezone": dr["timezone"],
        "comparison_label": dr["comparison_label"],
        "comparison_start_date": dr["comparison_start_date"],
        "comparison_end_date": dr["comparison_end_date"],
    }


def _fetch_totals(access_token: str, start_date: str | None, end_date: str | None) -> dict[str, Any]:
    rows = rest_rpc(
        "analytics_totals",
        access_token,
        params={"p_start_date": start_date, "p_end_date": end_date},
    )
    row = rows[0] if rows else {}
    total_income = _dec(row.get("total_income"))
    total_expenses = _dec(row.get("total_expenses"))
    balance = (total_income - total_expenses).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    savings = balance
    savings_rate = _pct(savings, total_income)
    return {
        "total_income": total_income,
        "total_expenses": total_expenses,
        "balance": balance,
        "savings": savings,
        "savings_rate": savings_rate,
        "income_count": int(row.get("income_count") or 0),
        "expense_count": int(row.get("expense_count") or 0),
        "transaction_count": int(row.get("total_count") or 0),
    }


def _serialize_totals(metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "total_income": _fmt(metrics["total_income"]),
        "total_expenses": _fmt(metrics["total_expenses"]),
        "balance": _fmt(metrics["balance"]),
        "savings": _fmt(metrics["savings"]),
        "savings_rate": _fmt(metrics["savings_rate"]),
        "income_count": metrics["income_count"],
        "expense_count": metrics["expense_count"],
        "transaction_count": metrics["transaction_count"],
    }


def _format_bucket_label(bucket_date: date, granularity: str) -> str:
    if granularity == "yearly":
        return str(bucket_date.year)
    if granularity == "monthly":
        return bucket_date.strftime("%b %Y")
    if granularity == "weekly":
        return f"Wk {bucket_date.strftime('%d %b')}"
    return bucket_date.strftime("%d %b")


def _generate_bucket_dates(start_d: date, end_d: date, granularity: str) -> list[date] | None:
    if granularity == "daily":
        if (end_d - start_d).days > 93:
            return None
        cur = start_d
        out = []
        while cur <= end_d:
            out.append(cur)
            cur += timedelta(days=1)
        return out

    if granularity == "weekly":
        cur = start_d - timedelta(days=start_d.weekday())
        last_wk = end_d - timedelta(days=end_d.weekday())
        out = []
        while cur <= last_wk:
            out.append(cur)
            cur += timedelta(days=7)
            if len(out) > 60:
                return None
        return out

    if granularity == "monthly":
        cur_y, cur_m = start_d.year, start_d.month
        end_ym = end_d.year * 12 + end_d.month
        out = []
        while (cur_y * 12 + cur_m) <= end_ym:
            out.append(date(cur_y, cur_m, 1))
            if len(out) > 36:
                return None
            if cur_m == 12:
                cur_y += 1
                cur_m = 1
            else:
                cur_m += 1
        return out

    if granularity == "yearly":
        if (end_d.year - start_d.year) > 20:
            return None
        return [date(y, 1, 1) for y in range(start_d.year, end_d.year + 1)]

    return None


def _fetch_time_series(
    access_token: str,
    dr: dict[str, Any],
    granularity: str,
) -> dict[str, Any]:
    if granularity not in VALID_GRANULARITIES:
        raise SupabaseRestError(
            "VALIDATION_ERROR",
            f"Unsupported group_by '{granularity}'. Allowed values: {', '.join(VALID_GRANULARITIES)}.",
            400,
        )

    rows = rest_rpc(
        "analytics_time_series",
        access_token,
        params={
            "p_start_date": dr["start_date"],
            "p_end_date": dr["end_date"],
            "p_granularity": granularity,
        },
    )

    if not rows:
        return {
            "date_range": _public_date_range(dr),
            "granularity": granularity,
            "has_data": False,
            "series": [],
            "positive_buckets": 0,
            "negative_buckets": 0,
        }

    by_bucket: dict[str, dict[str, Any]] = {}
    for row in rows:
        b_key = str(row["bucket_start"])
        inc = _dec(row.get("income"))
        exp = _dec(row.get("expenses"))
        sav = (inc - exp).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        by_bucket[b_key] = {
            "income": inc,
            "expenses": exp,
            "savings": sav,
            "transaction_count": int(row.get("transaction_count") or 0),
        }

    grid = _generate_bucket_dates(dr["_start_obj"], dr["_end_obj"], granularity)
    if grid is not None:
        ordered_dates = sorted(set(grid) | {date.fromisoformat(k) for k in by_bucket.keys()})
    else:
        ordered_dates = sorted(date.fromisoformat(k) for k in by_bucket.keys())

    series = []
    pos_count = 0
    neg_count = 0
    for d in ordered_dates:
        key = d.isoformat()
        vals = by_bucket.get(key)
        inc = vals["income"] if vals else ZERO
        exp = vals["expenses"] if vals else ZERO
        sav = (inc - exp).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        txn_cnt = vals["transaction_count"] if vals else 0
        if sav > ZERO:
            pos_count += 1
        elif sav < ZERO:
            neg_count += 1
        series.append(
            {
                "bucket_start": key,
                "label": _format_bucket_label(d, granularity),
                "income": _fmt(inc),
                "expenses": _fmt(exp),
                "savings": _fmt(sav),
                "is_positive": sav >= ZERO,
                "transaction_count": txn_cnt,
            }
        )

    return {
        "date_range": _public_date_range(dr),
        "granularity": granularity,
        "has_data": True,
        "series": series,
        "positive_buckets": pos_count,
        "negative_buckets": neg_count,
    }


def _fetch_category_breakdown(
    access_token: str,
    start_date: str,
    end_date: str,
    txn_type: str,
) -> tuple[list[dict[str, Any]], Decimal, int]:
    rows = rest_rpc(
        "analytics_category_breakdown",
        access_token,
        params={
            "p_start_date": start_date,
            "p_end_date": end_date,
            "p_type": txn_type,
        },
    )
    total_amount = sum((_dec(r.get("total_amount")) for r in rows), ZERO).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    total_count = sum(int(r.get("transaction_count") or 0) for r in rows)

    items = []
    for r in rows:
        amt = _dec(r.get("total_amount"))
        pct = _pct(amt, total_amount)
        items.append(
            {
                "category_id": r["category_id"],
                "name": r.get("name") or "Other",
                "icon": r.get("icon") or "circle-dot",
                "color": r.get("color") or "#64748B",
                "type": r.get("type") or txn_type,
                "amount": _fmt(amt),
                "percentage": _fmt(pct),
                "transaction_count": int(r.get("transaction_count") or 0),
                "_amount_dec": amt,
                "_pct_dec": pct,
            }
        )
    return items, total_amount, total_count


def _strip_internal_category_fields(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in item.items() if not k.startswith("_")} for item in items]


def _fetch_payment_method_breakdown(
    access_token: str,
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    rows = rest_rpc(
        "analytics_payment_method_breakdown",
        access_token,
        params={"p_start_date": start_date, "p_end_date": end_date},
    )
    by_method = {r["payment_method"]: r for r in rows if r.get("payment_method")}

    total_expenses = sum((_dec(r.get("expenses")) for r in rows), ZERO).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    total_income = sum((_dec(r.get("income")) for r in rows), ZERO).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    total_volume = sum((_dec(r.get("total_volume")) for r in rows), ZERO).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    total_count = sum(int(r.get("transaction_count") or 0) for r in rows)

    methods = []
    for method in PAYMENT_METHODS:
        row = by_method.get(method, {})
        inc = _dec(row.get("income"))
        exp = _dec(row.get("expenses"))
        vol = _dec(row.get("total_volume"))
        cnt = int(row.get("transaction_count") or 0)
        methods.append(
            {
                "payment_method": method,
                "label": PAYMENT_METHOD_LABELS.get(method, method),
                "income": _fmt(inc),
                "expenses": _fmt(exp),
                "total_volume": _fmt(vol),
                "expense_share_pct": _fmt(_pct(exp, total_expenses)),
                "volume_share_pct": _fmt(_pct(vol, total_volume)),
                "income_count": int(row.get("income_count") or 0),
                "expense_count": int(row.get("expense_count") or 0),
                "transaction_count": cnt,
                "_exp_dec": exp,
                "_vol_dec": vol,
            }
        )

    methods.sort(key=lambda m: (m["_vol_dec"], m["transaction_count"]), reverse=True)
    return {
        "has_data": total_count > 0,
        "total_income": _fmt(total_income),
        "total_expenses": _fmt(total_expenses),
        "total_volume": _fmt(total_volume),
        "total_count": total_count,
        "methods": [{k: v for k, v in m.items() if not k.startswith("_")} for m in methods],
        "_methods_raw": methods,
    }


def _fetch_channel_breakdown(
    access_token: str,
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    rows = rest_rpc(
        "analytics_channel_breakdown",
        access_token,
        params={"p_start_date": start_date, "p_end_date": end_date},
    )
    by_channel = {r["transaction_channel"]: r for r in rows if r.get("transaction_channel")}

    total_income = sum((_dec(r.get("income")) for r in rows), ZERO).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    total_expenses = sum((_dec(r.get("expenses")) for r in rows), ZERO).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    total_volume = sum((_dec(r.get("total_volume")) for r in rows), ZERO).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    total_count = sum(int(r.get("transaction_count") or 0) for r in rows)

    channels: dict[str, dict[str, Any]] = {}
    for ch in TRANSACTION_CHANNELS:
        row = by_channel.get(ch, {})
        inc = _dec(row.get("income"))
        exp = _dec(row.get("expenses"))
        vol = _dec(row.get("total_volume"))
        cnt = int(row.get("transaction_count") or 0)
        channels[ch] = {
            "channel": ch,
            "label": "Online" if ch == "online" else "Offline",
            "income": _fmt(inc),
            "expenses": _fmt(exp),
            "total_volume": _fmt(vol),
            "expense_percentage": _fmt(_pct(exp, total_expenses)),
            "income_percentage": _fmt(_pct(inc, total_income)),
            "volume_percentage": _fmt(_pct(vol, total_volume)),
            "count_percentage": _fmt(_pct(Decimal(cnt), Decimal(total_count))),
            "income_count": int(row.get("income_count") or 0),
            "expense_count": int(row.get("expense_count") or 0),
            "transaction_count": cnt,
        }

    return {
        "has_data": total_count > 0,
        "total_income": _fmt(total_income),
        "total_expenses": _fmt(total_expenses),
        "total_volume": _fmt(total_volume),
        "total_count": total_count,
        "channels": channels,
    }


def _inr_text(amount: Decimal) -> str:
    """Format Decimal cleanly for deterministic insight descriptions."""
    sign = "-" if amount < ZERO else ""
    abs_val = abs(amount).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    integer_part, dec_part = f"{abs_val:.2f}".split(".")
    if len(integer_part) > 3:
        last3 = integer_part[-3:]
        rest = integer_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        grouped = ",".join(reversed(groups)) + "," + last3
    else:
        grouped = integer_part
    return f"{sign}₹{grouped}.{dec_part}"


def get_analytics_summary(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    dr = resolve_date_range(user_ctx, query)
    token = user_ctx["access_token"]

    current = _fetch_totals(token, dr["start_date"], dr["end_date"])
    previous = _fetch_totals(token, dr["comparison_start_date"], dr["comparison_end_date"])
    all_time = _fetch_totals(token, None, dr["today"])

    income_chg = _pct_change(current["total_income"], previous["total_income"])
    expenses_chg = _pct_change(current["total_expenses"], previous["total_expenses"])
    balance_chg = _pct_change(current["balance"], previous["balance"])
    savings_chg = _pct_change(current["savings"], previous["savings"])
    rate_diff = (current["savings_rate"] - previous["savings_rate"]).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    metrics_payload = _serialize_totals(current)
    metrics_payload["overall_balance"] = _fmt(all_time["balance"])

    return {
        "date_range": _public_date_range(dr),
        "has_data": current["transaction_count"] > 0,
        "has_comparison_data": previous["transaction_count"] > 0,
        "metrics": metrics_payload,
        "previous_metrics": _serialize_totals(previous),
        "changes": {
            "income_change_pct": float(income_chg) if income_chg is not None else None,
            "expenses_change_pct": float(expenses_chg) if expenses_chg is not None else None,
            "balance_change_pct": float(balance_chg) if balance_chg is not None else None,
            "savings_change_pct": float(savings_chg) if savings_chg is not None else None,
            "savings_rate_diff_pct": float(rate_diff) if previous["transaction_count"] > 0 else None,
        },
    }


def get_income_expense_trend(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    dr = resolve_date_range(user_ctx, query)
    granularity = (query.get("group_by") or "monthly").strip().lower()
    return _fetch_time_series(user_ctx["access_token"], dr, granularity)


def get_savings_trend(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    dr = resolve_date_range(user_ctx, query)
    granularity = (query.get("group_by") or "monthly").strip().lower()
    return _fetch_time_series(user_ctx["access_token"], dr, granularity)


def get_category_breakdown(
    user_ctx: dict[str, Any],
    query: dict[str, str],
    *,
    forced_type: str | None = None,
) -> dict[str, Any]:
    dr = resolve_date_range(user_ctx, query)
    txn_type = forced_type or (query.get("type") or "expense").strip().lower()
    if txn_type not in ("income", "expense"):
        raise SupabaseRestError("VALIDATION_ERROR", "type must be 'expense' or 'income'.", 400)

    items, total_amount, total_count = _fetch_category_breakdown(
        user_ctx["access_token"],
        dr["start_date"],
        dr["end_date"],
        txn_type,
    )
    return {
        "date_range": _public_date_range(dr),
        "type": txn_type,
        "has_data": len(items) > 0,
        "total_amount": _fmt(total_amount),
        "total_count": total_count,
        "categories": _strip_internal_category_fields(items),
    }


def get_payment_method_breakdown(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    dr = resolve_date_range(user_ctx, query)
    data = _fetch_payment_method_breakdown(user_ctx["access_token"], dr["start_date"], dr["end_date"])
    data.pop("_methods_raw", None)
    data["date_range"] = _public_date_range(dr)
    return data


def get_channel_breakdown(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    dr = resolve_date_range(user_ctx, query)
    data = _fetch_channel_breakdown(user_ctx["access_token"], dr["start_date"], dr["end_date"])
    data["date_range"] = _public_date_range(dr)
    return data


def get_financial_insights(user_ctx: dict[str, Any], query: dict[str, str]) -> dict[str, Any]:
    dr = resolve_date_range(user_ctx, query)
    token = user_ctx["access_token"]

    current = _fetch_totals(token, dr["start_date"], dr["end_date"])
    previous = _fetch_totals(token, dr["comparison_start_date"], dr["comparison_end_date"])

    comp_window_desc = (
        f"{dr['start_date']} to {dr['end_date']} {dr['comparison_label']} "
        f"({dr['comparison_start_date']} to {dr['comparison_end_date']})"
    )

    if current["transaction_count"] == 0:
        return {
            "date_range": _public_date_range(dr),
            "insufficient_data": True,
            "has_comparison_data": previous["transaction_count"] > 0,
            "disclaimer": "Rule-based observations computed strictly from your recorded transactions — not financial advice.",
            "insights": [],
        }

    curr_exp_cats, _, _ = _fetch_category_breakdown(token, dr["start_date"], dr["end_date"], "expense")
    prev_exp_cats, _, _ = _fetch_category_breakdown(
        token, dr["comparison_start_date"], dr["comparison_end_date"], "expense"
    )
    pm_data = _fetch_payment_method_breakdown(token, dr["start_date"], dr["end_date"])
    channel_data = _fetch_channel_breakdown(token, dr["start_date"], dr["end_date"])

    insights: list[dict[str, Any]] = []

    # 1. Total Expense comparison vs comparison period
    if current["total_expenses"] > ZERO and previous["total_expenses"] > ZERO:
        exp_diff = current["total_expenses"] - previous["total_expenses"]
        exp_pct = _pct_change(current["total_expenses"], previous["total_expenses"])
        if exp_pct is not None:
            if exp_diff > ZERO:
                insights.append(
                    {
                        "id": "expense-trend-up",
                        "category": "spending_trend",
                        "tone": "warning",
                        "title": f"Your expenses increased by {abs(exp_pct)}% {dr['comparison_label']}",
                        "description": (
                            f"Spending reached {_inr_text(current['total_expenses'])} in this period "
                            f"compared with {_inr_text(previous['total_expenses'])} {dr['comparison_label']}."
                        ),
                        "reason": (
                            f"Total recorded expenses rose by {_inr_text(exp_diff)} across "
                            f"{current['expense_count']} expense transaction(s)."
                        ),
                        "comparison_period": comp_window_desc,
                    }
                )
            elif exp_diff < ZERO:
                insights.append(
                    {
                        "id": "expense-trend-down",
                        "category": "spending_trend",
                        "tone": "positive",
                        "title": f"Your expenses decreased by {abs(exp_pct)}% {dr['comparison_label']}",
                        "description": (
                            f"Spending dropped to {_inr_text(current['total_expenses'])} compared with "
                            f"{_inr_text(previous['total_expenses'])} {dr['comparison_label']}."
                        ),
                        "reason": f"Total recorded expenses were {_inr_text(abs(exp_diff))} lower than the comparison period.",
                        "comparison_period": comp_window_desc,
                    }
                )
    elif previous["transaction_count"] == 0:
        insights.append(
            {
                "id": "insufficient-comparison-history",
                "category": "history",
                "tone": "neutral",
                "title": "Comparison period has no recorded transactions",
                "description": (
                    f"No transactions were found in the comparison window ({dr['comparison_start_date']} to {dr['comparison_end_date']})."
                ),
                "reason": "Period-over-period percentage comparisons require historical records in the preceding window.",
                "comparison_period": comp_window_desc,
            }
        )

    # 2. Highest spending category + concentration observation
    if curr_exp_cats:
        top_cat = curr_exp_cats[0]
        top_pct = top_cat["_pct_dec"]
        is_concentrated = top_pct >= Decimal("50.00")
        insights.append(
            {
                "id": "top-spending-category",
                "category": "category_concentration",
                "tone": "warning" if is_concentrated else "neutral",
                "title": (
                    f"Spending is concentrated in {top_cat['name']} ({top_cat['percentage']}%)"
                    if is_concentrated
                    else f"Your highest spending category is {top_cat['name']}"
                ),
                "description": (
                    f"{top_cat['name']} accounts for {_inr_text(top_cat['_amount_dec'])} "
                    f"({top_cat['percentage']}% of expenses across {top_cat['transaction_count']} transaction(s))."
                ),
                "reason": (
                    f"{top_cat['name']} represents the largest share of your {_inr_text(current['total_expenses'])} total expenses "
                    "in the selected date range."
                ),
                "comparison_period": f"{dr['start_date']} to {dr['end_date']}",
            }
        )

    # 3. Notable category-level change vs previous period
    prev_cat_map = {c["category_id"]: c for c in prev_exp_cats}
    best_cat_shift = None
    for cat in curr_exp_cats:
        prev_cat = prev_cat_map.get(cat["category_id"])
        if prev_cat and prev_cat["_amount_dec"] > ZERO:
            shift_pct = _pct_change(cat["_amount_dec"], prev_cat["_amount_dec"])
            if shift_pct is not None and abs(shift_pct) >= Decimal("10.00"):
                diff_amt = cat["_amount_dec"] - prev_cat["_amount_dec"]
                if best_cat_shift is None or abs(diff_amt) > abs(best_cat_shift["diff"]):
                    best_cat_shift = {
                        "name": cat["name"],
                        "curr": cat["_amount_dec"],
                        "prev": prev_cat["_amount_dec"],
                        "diff": diff_amt,
                        "pct": shift_pct,
                    }
    if best_cat_shift is not None:
        decreased = best_cat_shift["diff"] < ZERO
        verb = "decreased" if decreased else "increased"
        insights.append(
            {
                "id": "category-period-shift",
                "category": "category_shift",
                "tone": "positive" if decreased else "warning",
                "title": f"Your {best_cat_shift['name']} expenses {verb} by {abs(best_cat_shift['pct'])}%",
                "description": (
                    f"{best_cat_shift['name']} changed from {_inr_text(best_cat_shift['prev'])} "
                    f"to {_inr_text(best_cat_shift['curr'])} {dr['comparison_label']}."
                ),
                "reason": (
                    f"Category total moved by {_inr_text(abs(best_cat_shift['diff']))} between the two periods."
                ),
                "comparison_period": comp_window_desc,
            }
        )

    # 4. Payment instrument comparison (UPI vs Cash or top two active expense instruments)
    active_exp_methods = [m for m in pm_data.get("_methods_raw", []) if m["_exp_dec"] > ZERO]
    active_exp_methods.sort(key=lambda m: m["_exp_dec"], reverse=True)
    if len(active_exp_methods) >= 2:
        m1, m2 = active_exp_methods[0], active_exp_methods[1]
        insights.append(
            {
                "id": "payment-method-comparison",
                "category": "payment_method",
                "tone": "neutral",
                "title": f"You spent more through {m1['label']} than {m2['label']}",
                "description": (
                    f"{m1['label']} expenses totaled {_inr_text(m1['_exp_dec'])} ({m1['expense_count']} txn) "
                    f"vs {_inr_text(m2['_exp_dec'])} ({m2['expense_count']} txn) via {m2['label']}."
                ),
                "reason": f"{m1['label']} leads your expense payment volume in this range at {m1['expense_share_pct']}%.",
                "comparison_period": f"{dr['start_date']} to {dr['end_date']}",
            }
        )
    elif len(active_exp_methods) == 1:
        m1 = active_exp_methods[0]
        insights.append(
            {
                "id": "payment-method-primary",
                "category": "payment_method",
                "tone": "neutral",
                "title": f"All recorded expenses used {m1['label']}",
                "description": f"{m1['label']} accounts for 100.00% of expenses ({_inr_text(m1['_exp_dec'])}).",
                "reason": f"Only {m1['label']} has expense transactions in the selected period.",
                "comparison_period": f"{dr['start_date']} to {dr['end_date']}",
            }
        )

    # 5. Savings trend vs previous period
    if previous["transaction_count"] > 0:
        sav_diff = current["savings"] - previous["savings"]
        if sav_diff > ZERO:
            insights.append(
                {
                    "id": "savings-improved",
                    "category": "savings",
                    "tone": "positive",
                    "title": f"Your savings improved {dr['comparison_label']}",
                    "description": (
                        f"Net savings reached {_inr_text(current['savings'])} "
                        f"({current['savings_rate']}% rate), up {_inr_text(sav_diff)} from {_inr_text(previous['savings'])}."
                    ),
                    "reason": "The gap between period income and period expenses widened favorably.",
                    "comparison_period": comp_window_desc,
                }
            )
        elif sav_diff < ZERO:
            insights.append(
                {
                    "id": "savings-lower",
                    "category": "savings",
                    "tone": "negative" if current["savings"] < ZERO else "warning",
                    "title": f"Net savings declined {dr['comparison_label']}",
                    "description": (
                        f"Net savings stood at {_inr_text(current['savings'])} compared with "
                        f"{_inr_text(previous['savings'])} {dr['comparison_label']}."
                    ),
                    "reason": f"Retained net balance was {_inr_text(abs(sav_diff))} lower over the selected window.",
                    "comparison_period": comp_window_desc,
                }
            )
    elif current["total_income"] > ZERO or current["total_expenses"] > ZERO:
        insights.append(
            {
                "id": "current-savings-position",
                "category": "savings",
                "tone": "positive" if current["savings"] >= ZERO else "negative",
                "title": (
                    f"Net savings rate is {current['savings_rate']}%"
                    if current["total_income"] > ZERO
                    else "Expenses recorded with zero income in period"
                ),
                "description": (
                    f"Income of {_inr_text(current['total_income'])} minus expenses of {_inr_text(current['total_expenses'])} "
                    f"leaves {_inr_text(current['savings'])}."
                ),
                "reason": "Calculated directly as (Total Income - Total Expenses) for the active range.",
                "comparison_period": f"{dr['start_date']} to {dr['end_date']}",
            }
        )

    # 6. Online vs Offline channel distribution
    online_exp = _dec(channel_data["channels"]["online"]["expenses"])
    offline_exp = _dec(channel_data["channels"]["offline"]["expenses"])
    if online_exp > ZERO or offline_exp > ZERO:
        dominant = "Online" if online_exp >= offline_exp else "Offline"
        dom_pct = (
            channel_data["channels"]["online"]["expense_percentage"]
            if dominant == "Online"
            else channel_data["channels"]["offline"]["expense_percentage"]
        )
        insights.append(
            {
                "id": "channel-mix",
                "category": "channel_mix",
                "tone": "neutral",
                "title": f"{dominant} transactions represent {dom_pct}% of spending",
                "description": (
                    f"Online expenses: {_inr_text(online_exp)} ({channel_data['channels']['online']['expense_count']} txn) • "
                    f"Offline expenses: {_inr_text(offline_exp)} ({channel_data['channels']['offline']['expense_count']} txn)."
                ),
                "reason": "Measured strictly from the stored transaction_channel field on your ledger.",
                "comparison_period": f"{dr['start_date']} to {dr['end_date']}",
            }
        )

    return {
        "date_range": _public_date_range(dr),
        "insufficient_data": False,
        "has_comparison_data": previous["transaction_count"] > 0,
        "disclaimer": "Rule-based observations computed strictly from your recorded transactions — not financial advice.",
        "insights": insights,
    }
