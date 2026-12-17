from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from statistics import median
from typing import Any
from app.services.analytics_service import (
    TWO_PLACES,
    ZERO,
    _fmt,
    _inr_text,
    _pct,
    _pct_change,
)
from app.services.insights.context_loader import load_financial_context

WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def analyze_spending_patterns(
    user_ctx: dict[str, Any],
    query: dict[str, str],
    *,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Detect category spending trends, top spending categories, payment method usage,
    online vs offline mix, weekday habits, daily/weekly averages, and weekly spikes
    using verified user history.
    """
    ctx = context or load_financial_context(user_ctx, query)
    curr = ctx["curr_totals"]
    prev = ctx["prev_totals"]
    start_d = ctx["start_d"]
    end_d = ctx["end_d"]
    period_expenses = ctx["period_expenses"]
    curr_cats = ctx["curr_exp_cats"]
    prev_cats = ctx["prev_exp_cats"]
    pm_data = ctx["pm_data"]
    ch_data = ctx["channel_data"]

    if curr["expense_count"] == 0 and curr["transaction_count"] == 0:
        return {
            "date_range": ctx["date_range"],
            "insufficient_data": True,
            "patterns": [],
            "metrics": {
                "average_daily_spending": "0.00",
                "average_weekly_spending": "0.00",
                "highest_spending_weekday": None,
                "consistency_label": "Insufficient data",
            },
            "category_trends": [],
            "frequent_categories": [],
            "weekday_breakdown": [],
            "payment_method_summary": [],
            "channel_comparison": ch_data["channels"],
            "weekly_trend": [],
        }

    patterns: list[dict[str, Any]] = []
    span_days = max(1, (end_d - start_d).days + 1)
    weeks_in_span = max(Decimal("1"), Decimal(str(span_days)) / Decimal("7"))
    avg_daily = (curr["total_expenses"] / Decimal(str(span_days))).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    avg_weekly = (curr["total_expenses"] / weeks_in_span).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    # A. Category Spending Trends (current vs comparable previous window)
    prev_cat_map = {str(c["category_id"]): c for c in prev_cats}
    category_trends: list[dict[str, Any]] = []
    for cat in curr_cats:
        cid = str(cat["category_id"])
        curr_amt = cat["_amount_dec"]
        prev_cat = prev_cat_map.get(cid)
        prev_amt = prev_cat["_amount_dec"] if prev_cat else ZERO
        pct_chg = _pct_change(curr_amt, prev_amt) if prev_amt > ZERO else None
        direction = (
            "flat"
            if pct_chg is None or pct_chg == ZERO
            else ("increased" if pct_chg > ZERO else "decreased")
        )
        category_trends.append(
            {
                "category_id": cid,
                "name": cat["name"],
                "color": cat["color"],
                "current_amount": _fmt(curr_amt),
                "previous_amount": _fmt(prev_amt),
                "change_amount": _fmt(curr_amt - prev_amt),
                "change_pct": float(pct_chg) if pct_chg is not None else None,
                "direction": direction,
                "share_pct": cat["percentage"],
                "transaction_count": cat["transaction_count"],
            }
        )
        if pct_chg is not None and abs(pct_chg) >= Decimal("10.00") and abs(curr_amt - prev_amt) >= Decimal("100.00"):
            patterns.append(
                {
                    "dedup_key": f"pattern:cat_trend:{cid}:{start_d.isoformat()}:{end_d.isoformat()}",
                    "insight_type": "spending_pattern",
                    "subtype": "category_trend",
                    "priority": "high" if pct_chg >= Decimal("25.00") else ("medium" if pct_chg > ZERO else "low"),
                    "confidence": 0.92,
                    "related_category_id": cid,
                    "title": f"Your {cat['name']} expenses {direction} by {abs(pct_chg)}% {ctx['date_range']['comparison_label']}",
                    "description": (
                        f"{cat['name']} moved from {_inr_text(prev_amt)} to {_inr_text(curr_amt)} "
                        f"across {cat['transaction_count']} transaction(s)."
                    ),
                    "evidence": {
                        "category_name": cat["name"],
                        "current_amount": _fmt(curr_amt),
                        "previous_amount": _fmt(prev_amt),
                        "change_pct": float(pct_chg),
                        "comparison_window": f"{ctx['date_range']['comparison_start_date']} to {ctx['date_range']['comparison_end_date']}",
                    },
                    "action_url": f"/transactions?category_id={cid}",
                }
            )

    # B. Frequent / Top Spending Categories
    frequent_categories = [
        {
            "category_id": str(c["category_id"]),
            "name": c["name"],
            "amount": c["amount"],
            "percentage": c["percentage"],
            "transaction_count": c["transaction_count"],
        }
        for c in curr_cats[:5]
    ]
    if curr_cats:
        top = curr_cats[0]
        patterns.append(
            {
                "dedup_key": f"pattern:top_cat:{top['category_id']}:{start_d.isoformat()}:{end_d.isoformat()}",
                "insight_type": "spending_pattern",
                "subtype": "frequent_category",
                "priority": "medium" if top["_pct_dec"] >= Decimal("35.00") else "informational",
                "confidence": 0.95,
                "related_category_id": str(top["category_id"]),
                "title": f"{top['name']} accounts for {top['percentage']}% of your total expenses",
                "description": (
                    f"{_inr_text(top['_amount_dec'])} spent across {top['transaction_count']} transaction(s) out of "
                    f"{_inr_text(curr['total_expenses'])} total expenses."
                ),
                "evidence": {
                    "category_name": top["name"],
                    "category_amount": top["amount"],
                    "total_expenses": _fmt(curr["total_expenses"]),
                    "share_pct": float(top["percentage"]),
                    "transaction_count": top["transaction_count"],
                },
                "action_url": f"/transactions?category_id={top['category_id']}",
            }
        )

    # C. Payment Method Behaviour (across all transactions & expense count)
    methods_raw = pm_data.get("_methods_raw", [])
    total_txn_cnt = sum(int(m.get("transaction_count") or 0) for m in methods_raw)
    pm_summary = []
    for m in methods_raw:
        txn_cnt = int(m.get("transaction_count") or 0)
        count_share = _pct(Decimal(txn_cnt), Decimal(total_txn_cnt)) if total_txn_cnt > 0 else ZERO
        pm_summary.append(
            {
                "payment_method": m["payment_method"],
                "label": m["label"],
                "total_count": txn_cnt,
                "expense_count": int(m.get("expense_count") or 0),
                "expense_amount": m["expenses"],
                "expense_share_pct": m["expense_share_pct"],
                "count_share_pct": float(count_share),
            }
        )
    pm_sorted_cnt = sorted([p for p in pm_summary if p["total_count"] > 0], key=lambda x: x["total_count"], reverse=True)
    if pm_sorted_cnt and total_txn_cnt >= 2:
        top_pm = pm_sorted_cnt[0]
        patterns.append(
            {
                "dedup_key": f"pattern:payment_method:{top_pm['payment_method']}:{start_d.isoformat()}:{end_d.isoformat()}",
                "insight_type": "spending_pattern",
                "subtype": "payment_method",
                "priority": "informational",
                "confidence": 0.94,
                "related_category_id": None,
                "title": f"You made {top_pm['count_share_pct']}% of your transactions using {top_pm['label']}",
                "description": (
                    f"{top_pm['total_count']} out of {total_txn_cnt} transactions used {top_pm['label']} "
                    f"(₹{top_pm['expense_amount']} in expenses)."
                ),
                "evidence": {
                    "payment_method": top_pm["label"],
                    "transaction_count": top_pm["total_count"],
                    "total_transactions": total_txn_cnt,
                    "count_share_pct": top_pm["count_share_pct"],
                },
                "action_url": f"/transactions?payment_method={top_pm['payment_method']}",
            }
        )

    # D. Online vs Offline Behaviour
    online_exp = Decimal(str(ch_data["channels"]["online"]["expenses"]))
    offline_exp = Decimal(str(ch_data["channels"]["offline"]["expenses"]))
    if online_exp > ZERO or offline_exp > ZERO:
        dominant = "online" if online_exp >= offline_exp else "offline"
        other = "offline" if dominant == "online" else "online"
        dom_pct = ch_data["channels"][dominant]["expense_percentage"]
        patterns.append(
            {
                "dedup_key": f"pattern:channel:{dominant}:{start_d.isoformat()}:{end_d.isoformat()}",
                "insight_type": "spending_pattern",
                "subtype": "online_vs_offline",
                "priority": "informational",
                "confidence": 0.95,
                "related_category_id": None,
                "title": f"Your {dominant} spending is higher than your {other} spending in this period",
                "description": (
                    f"Online expenses totaled {_inr_text(online_exp)} ({ch_data['channels']['online']['expense_percentage']}%) "
                    f"vs offline expenses of {_inr_text(offline_exp)} ({ch_data['channels']['offline']['expense_percentage']}%)."
                ),
                "evidence": {
                    "dominant_channel": dominant,
                    "online_expenses": _fmt(online_exp),
                    "offline_expenses": _fmt(offline_exp),
                    "dominant_share_pct": dom_pct,
                },
                "action_url": f"/transactions?transaction_channel={dominant}",
            }
        )

    # E. Daily & Weekly Behaviour (Weekday distribution requires sufficient history: >=14 days and >=10 expenses)
    weekday_buckets = {i: {"total": ZERO, "count": 0} for i in range(7)}
    for txn in period_expenses:
        wd = txn["transaction_date"].weekday()
        weekday_buckets[wd]["total"] += txn["amount"]
        weekday_buckets[wd]["count"] += 1

    weekday_breakdown = [
        {
            "weekday_index": i,
            "weekday": WEEKDAY_NAMES[i],
            "short_label": WEEKDAY_NAMES[i][:3],
            "total_amount": float(weekday_buckets[i]["total"]),
            "total_formatted": _fmt(weekday_buckets[i]["total"]),
            "transaction_count": weekday_buckets[i]["count"],
            "average_per_txn": _fmt(
                weekday_buckets[i]["total"] / Decimal(weekday_buckets[i]["count"])
                if weekday_buckets[i]["count"] > 0
                else ZERO
            ),
        }
        for i in range(7)
    ]

    sufficient_weekday_history = span_days >= 14 and len(period_expenses) >= 10
    highest_weekday = None
    if sufficient_weekday_history:
        top_wd = max(weekday_breakdown, key=lambda x: Decimal(x["total_formatted"]))
        if Decimal(top_wd["total_formatted"]) > ZERO:
            highest_weekday = top_wd["weekday"]
            patterns.append(
                {
                    "dedup_key": f"pattern:weekday:{top_wd['weekday'].lower()}:{start_d.isoformat()}:{end_d.isoformat()}",
                    "insight_type": "spending_pattern",
                    "subtype": "weekday_behaviour",
                    "priority": "informational",
                    "confidence": 0.85,
                    "related_category_id": None,
                    "title": f"{top_wd['weekday']} is your highest spending weekday",
                    "description": (
                        f"You spent {_inr_text(Decimal(top_wd['total_formatted']))} across {top_wd['transaction_count']} transaction(s) on {top_wd['weekday']}s "
                        f"(period daily average: {_inr_text(avg_daily)}/day)."
                    ),
                    "evidence": {
                        "highest_weekday": top_wd["weekday"],
                        "weekday_total": top_wd["total_formatted"],
                        "average_daily_spending": _fmt(avg_daily),
                        "average_weekly_spending": _fmt(avg_weekly),
                    },
                    "action_url": "/transactions",
                }
            )

    # Weekly trend consistency & spikes
    weekly_rows = [
        {
            "week_start": str(w["bucket_start"]),
            "expenses": float(Decimal(str(w.get("expenses") or "0.00"))),
            "income": float(Decimal(str(w.get("income") or "0.00"))),
        }
        for w in ctx["weekly_series"]
    ]
    non_zero_weeks = [w["expenses"] for w in weekly_rows if w["expenses"] > 0]
    consistency_label = "Insufficient history"
    if len(non_zero_weeks) >= 3:
        wk_med = median(non_zero_weeks)
        mean_wk = sum(non_zero_weeks) / len(non_zero_weeks)
        spread = (
            (sum((x - mean_wk) ** 2 for x in non_zero_weeks) / len(non_zero_weeks)) ** 0.5 / mean_wk
            if mean_wk > 0
            else 0
        )
        if spread <= 0.25:
            consistency_label = "Steady weekly spending"
        elif spread <= 0.55:
            consistency_label = "Moderate variation"
        else:
            consistency_label = "Variable / spike-prone"
        if weekly_rows and wk_med > 0 and weekly_rows[-1]["expenses"] > max(wk_med * 1.5, mean_wk * 1.4):
            patterns.append(
                {
                    "dedup_key": f"pattern:weekly_spike:{weekly_rows[-1]['week_start']}",
                    "insight_type": "spending_pattern",
                    "subtype": "weekly_spike",
                    "priority": "medium",
                    "confidence": 0.82,
                    "related_category_id": None,
                    "title": "Recent weekly spending is higher than your trailing weekly median",
                    "description": (
                        f"Week of {weekly_rows[-1]['week_start']} reached {_inr_text(Decimal(str(weekly_rows[-1]['expenses'])))} "
                        f"vs trailing median of {_inr_text(Decimal(f'{wk_med:.2f}'))}/week."
                    ),
                    "evidence": {
                        "recent_week_expenses": f"{weekly_rows[-1]['expenses']:.2f}",
                        "trailing_weekly_median": f"{wk_med:.2f}",
                    },
                    "action_url": "/transactions",
                }
            )

    return {
        "date_range": ctx["date_range"],
        "insufficient_data": False,
        "sufficient_weekday_history": sufficient_weekday_history,
        "metrics": {
            "total_expenses": _fmt(curr["total_expenses"]),
            "total_income": _fmt(curr["total_income"]),
            "average_daily_spending": _fmt(avg_daily),
            "average_weekly_spending": _fmt(avg_weekly),
            "highest_spending_weekday": highest_weekday,
            "consistency_label": consistency_label,
            "span_days": span_days,
        },
        "patterns": patterns,
        "category_trends": category_trends,
        "frequent_categories": frequent_categories,
        "payment_method_summary": pm_summary,
        "channel_comparison": ch_data["channels"],
        "weekday_breakdown": weekday_breakdown,
        "weekly_trend": weekly_rows,
    }
