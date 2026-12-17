from datetime import date
from decimal import Decimal
from typing import Any
from app.services.analytics_service import ZERO, _dec, _fmt, _inr_text
from app.services.insights.context_loader import load_financial_context


def generate_smart_recommendations(
    user_ctx: dict[str, Any],
    query: dict[str, str],
    *,
    context: dict[str, Any] | None = None,
    patterns_result: dict[str, Any] | None = None,
    anomalies_result: dict[str, Any] | None = None,
    savings_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Deterministic rule-based recommendation engine grounded strictly in verified
    category trends, budgets, recurring schedules, anomalies, and savings metrics.
    Never invents generic advice and never modifies budgets or transactions automatically.
    """
    ctx = context or load_financial_context(user_ctx, query)
    start_str = ctx["date_range"]["start_date"]
    end_str = ctx["date_range"]["end_date"]

    if patterns_result is None:
        from app.services.insights.spending_analyzer import analyze_spending_patterns
        patterns_result = analyze_spending_patterns(user_ctx, query, context=ctx)
    if anomalies_result is None:
        from app.services.insights.anomaly_detector import detect_spending_anomalies
        anomalies_result = detect_spending_anomalies(user_ctx, query, context=ctx)
    if savings_result is None:
        from app.services.insights.savings_analyzer import analyze_savings_and_habits
        savings_result = analyze_savings_and_habits(user_ctx, query, context=ctx)

    recommendations: list[dict[str, Any]] = []

    # 1. Review rapidly increasing categories (+20% AND +₹500)
    for cat in patterns_result.get("category_trends", []):
        chg_pct = cat.get("change_pct")
        chg_amt = _dec(cat.get("change_amount"))
        if chg_pct is not None and chg_pct >= 20.0 and chg_amt >= Decimal("500.00"):
            cid = cat["category_id"]
            recommendations.append(
                {
                    "id": f"rec-cat-surge-{cid}",
                    "dedup_key": f"rec:cat_surge:{cid}:{start_str}:{end_str}",
                    "insight_type": "recommendation",
                    "title": f"Review rising {cat['name']} spending (+{chg_pct}%)",
                    "description": (
                        f"{cat['name']} rose by {_inr_text(chg_amt)} compared with the previous period "
                        f"({_inr_text(_dec(cat['previous_amount']))} to {_inr_text(_dec(cat['current_amount']))}). "
                        "Inspect recent transactions in this category to confirm discretionary increases."
                    ),
                    "evidence": {
                        "category_name": cat["name"],
                        "current_amount": cat["current_amount"],
                        "previous_amount": cat["previous_amount"],
                        "change_pct": chg_pct,
                        "transaction_count": cat["transaction_count"],
                    },
                    "period_start": start_str,
                    "period_end": end_str,
                    "priority": "high" if chg_pct >= 40.0 else "medium",
                    "confidence": 0.90,
                    "related_category_id": cid,
                    "related_transaction_id": None,
                    "related_budget_id": None,
                    "suggested_action": f"Inspect {cat['name']} transactions and set or tighten a category budget.",
                    "action_url": f"/transactions?category_id={cid}",
                }
            )
            break

    # 2. Frequently exceeded or critical budgets (>= 90% utilization)
    start_d = ctx["start_d"]
    end_d = ctx["end_d"]
    critical_budgets = [
        b
        for b in ctx["budgets"]
        if b.get("status") in ("exceeded", "critical")
        and date.fromisoformat(b["start_date"]) <= end_d
        and date.fromisoformat(b["end_date"]) >= start_d
    ]
    critical_budgets.sort(key=lambda b: float(b.get("utilization_percentage") or 0), reverse=True)
    for b in critical_budgets[:2]:
        scope_name = b.get("scope_name") or "Overall Budget"
        util = b.get("utilization_percentage", "0")
        is_exceeded = b.get("status") == "exceeded"
        recommendations.append(
            {
                "id": f"rec-budget-{b['id']}",
                "dedup_key": f"rec:budget:{b['id']}:{b['status']}:{b['start_date']}:{b['end_date']}",
                "insight_type": "recommendation",
                "title": (
                    f"Rebalance {scope_name} budget ({util}% used — exceeded)"
                    if is_exceeded
                    else f"Monitor {scope_name} budget nearing limit ({util}%)"
                ),
                "description": (
                    f"You spent ₹{b['spent_amount']} against your ₹{b['amount']} cap "
                    f"for {b['start_date']} to {b['end_date']}. Consider reviewing upcoming category expenses or adjusting next period's target."
                ),
                "evidence": {
                    "budget_scope": scope_name,
                    "budget_limit": b["amount"],
                    "spent_amount": b["spent_amount"],
                    "utilization_pct": float(util),
                    "budget_window": f"{b['start_date']} to {b['end_date']}",
                },
                "period_start": start_str,
                "period_end": end_str,
                "priority": "critical" if is_exceeded else "high",
                "confidence": 0.96,
                "related_category_id": b.get("category_id"),
                "related_transaction_id": None,
                "related_budget_id": b["id"],
                "suggested_action": f"Review {scope_name} allocation in Budgets.",
                "action_url": "/budgets",
            }
        )

    # 3. Review recurring subscriptions / commitments when burden >= 35% or >= 3 active expense schedules
    sav_m = savings_result.get("metrics", {})
    rec_burden = Decimal(str(sav_m.get("recurring_burden_pct") or "0.00"))
    active_exp_rec = [
        s for s in ctx["recurring_schedules"] if s.get("status") == "active" and s.get("transaction_type") == "expense"
    ]
    if rec_burden >= Decimal("35.00") or len(active_exp_rec) >= 3:
        monthly_rec_amt = sav_m.get("monthly_recurring_commitment", "0.00")
        recommendations.append(
            {
                "id": "rec-recurring-audit",
                "dedup_key": f"rec:recurring_audit:{start_str}:{end_str}",
                "insight_type": "recommendation",
                "title": f"Audit {len(active_exp_rec)} active recurring expense commitment(s)",
                "description": (
                    f"Recurring expenses account for {rec_burden}% of period spending "
                    f"(estimated ₹{monthly_rec_amt}/month). Pausing or cancelling unused subscriptions increases flexible cashflow."
                ),
                "evidence": {
                    "active_expense_schedules": len(active_exp_rec),
                    "recurring_burden_pct": float(rec_burden),
                    "estimated_monthly_recurring": monthly_rec_amt,
                },
                "period_start": start_str,
                "period_end": end_str,
                "priority": "high" if rec_burden >= Decimal("50.00") else "medium",
                "confidence": 0.91,
                "related_category_id": None,
                "related_transaction_id": None,
                "related_budget_id": None,
                "suggested_action": "Open Recurring Schedules to review or pause low-value commitments.",
                "action_url": "/recurring",
            }
        )

    # 4. Monitor unusually high spending anomalies
    top_anomalies = anomalies_result.get("anomalies", [])
    if top_anomalies:
        top_a = top_anomalies[0]
        ev = top_a["evidence"]
        recommendations.append(
            {
                "id": f"rec-anomaly-{top_a['related_transaction_id']}",
                "dedup_key": f"rec:anomaly:{top_a['related_transaction_id']}",
                "insight_type": "recommendation",
                "title": f"Verify unusually large {ev['category_name']} expense ({ev['transaction_title']})",
                "description": (
                    f"₹{ev['amount']} on {ev['transaction_date']} is {ev['median_multiple']}x higher than your typical "
                    f"{ev['category_name']} median (₹{ev['category_median']}). Confirm whether this was a planned one-off purchase."
                ),
                "evidence": ev,
                "period_start": start_str,
                "period_end": end_str,
                "priority": "high" if top_a["severity"] in ("high", "critical") else "medium",
                "confidence": top_a["confidence"],
                "related_category_id": top_a.get("related_category_id"),
                "related_transaction_id": top_a.get("related_transaction_id"),
                "related_budget_id": None,
                "suggested_action": "Inspect transaction details and adjust category budget if recurring.",
                "action_url": top_a.get("action_url") or "/transactions",
            }
        )

    # 5. Negative savings / low savings rate recommendation
    if sav_m.get("negative_savings") and not sav_m.get("zero_income"):
        shortfall = abs(_dec(sav_m.get("net_savings")))
        top_cat = patterns_result.get("frequent_categories", [None])[0]
        recommendations.append(
            {
                "id": "rec-close-deficit",
                "dedup_key": f"rec:deficit:{start_str}:{end_str}",
                "insight_type": "recommendation",
                "title": f"Close ₹{_fmt(shortfall)} cashflow deficit against this period's income",
                "description": (
                    f"Your spending (₹{sav_m['total_expenses']}) exceeded recorded income (₹{sav_m['total_income']}) "
                    + (
                        f"with {top_cat['name']} representing {top_cat['percentage']}% of expenses."
                        if top_cat
                        else "during the selected period."
                    )
                ),
                "evidence": {
                    "total_income": sav_m["total_income"],
                    "total_expenses": sav_m["total_expenses"],
                    "deficit_amount": _fmt(shortfall),
                    "top_category": top_cat["name"] if top_cat else None,
                },
                "period_start": start_str,
                "period_end": end_str,
                "priority": "critical",
                "confidence": 0.95,
                "related_category_id": top_cat["category_id"] if top_cat else None,
                "related_transaction_id": None,
                "related_budget_id": None,
                "suggested_action": "Compare expenses against previous months and trim discretionary categories.",
                "action_url": "/analytics",
            }
        )
    elif not sav_m.get("zero_income") and _dec(sav_m.get("total_income")) > ZERO:
        sav_rate_dec = _dec(sav_m.get("savings_rate"))
        if sav_rate_dec >= Decimal("20.00"):
            recommendations.append(
                {
                    "id": "rec-maintain-savings-consistency",
                    "dedup_key": f"rec:savings_consistent:{start_str}:{end_str}",
                    "insight_type": "recommendation",
                    "title": f"Maintain your {sav_m['savings_rate']}% savings pace across upcoming cycles",
                    "description": (
                        f"You retained ₹{sav_m['net_savings']} out of ₹{sav_m['total_income']} recorded income "
                        f"({sav_m['savings_consistency_pct']}% positive-savings month consistency)."
                    ),
                    "evidence": {
                        "savings_rate": float(sav_rate_dec),
                        "net_savings": sav_m["net_savings"],
                        "savings_consistency_pct": sav_m["savings_consistency_pct"],
                    },
                    "period_start": start_str,
                    "period_end": end_str,
                    "priority": "low",
                    "confidence": 0.92,
                    "related_category_id": None,
                    "related_transaction_id": None,
                    "related_budget_id": None,
                    "suggested_action": "Keep monthly category budgets active to protect this savings buffer.",
                    "action_url": "/budgets",
                }
            )
        elif sav_rate_dec < Decimal("15.00"):
            recommendations.append(
                {
                    "id": "rec-improve-savings-margin",
                    "dedup_key": f"rec:savings_margin:{start_str}:{end_str}",
                    "insight_type": "recommendation",
                    "title": f"Increase net savings margin from {sav_m['savings_rate']}% toward a steady target",
                    "description": (
                        f"Compare current category spending (₹{sav_m['total_expenses']}) with previous periods "
                        "to create additional monthly breathing room."
                    ),
                    "evidence": {
                        "savings_rate": float(sav_rate_dec),
                        "total_income": sav_m["total_income"],
                        "total_expenses": sav_m["total_expenses"],
                    },
                    "period_start": start_str,
                    "period_end": end_str,
                    "priority": "medium",
                    "confidence": 0.88,
                    "related_category_id": None,
                    "related_transaction_id": None,
                    "related_budget_id": None,
                    "suggested_action": "Compare this period's expenses against prior months in Analytics.",
                    "action_url": "/analytics",
                }
            )

    priority_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3, "informational": 4}
    recommendations.sort(key=lambda r: priority_rank.get(r["priority"], 4))

    return {
        "date_range": ctx["date_range"],
        "insufficient_data": ctx["curr_totals"]["transaction_count"] == 0,
        "recommendations": recommendations,
    }
