from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from app.services.analytics_service import (
    HUNDRED,
    TWO_PLACES,
    ZERO,
    _dec,
    _fmt,
    _inr_text,
    _pct,
    _pct_change,
)
from app.services.insights.context_loader import load_financial_context

FREQUENCY_TO_MONTHLY_FACTOR = {
    "daily": Decimal("30.0"),
    "weekly": Decimal("4.33"),
    "biweekly": Decimal("2.17"),
    "monthly": Decimal("1.0"),
    "quarterly": Decimal("0.3333"),
    "half_yearly": Decimal("0.1667"),
    "yearly": Decimal("0.0833"),
    "custom": Decimal("1.0"),
}


def _monthly_equivalent_recurring(schedules: list[dict[str, Any]]) -> Decimal:
    total = ZERO
    for s in schedules:
        if s.get("status") != "active" or s.get("transaction_type") != "expense":
            continue
        amt = _dec(s.get("amount"))
        freq = s.get("recurrence_frequency") or "monthly"
        if freq == "custom":
            interval = max(1, int(s.get("recurrence_interval") or 1))
            unit = s.get("recurrence_unit") or "months"
            if unit == "days":
                factor = Decimal("30") / Decimal(interval)
            elif unit == "weeks":
                factor = Decimal("4.33") / Decimal(interval)
            elif unit == "years":
                factor = Decimal("1") / Decimal(interval * 12)
            else:
                factor = Decimal("1") / Decimal(interval)
        else:
            factor = FREQUENCY_TO_MONTHLY_FACTOR.get(freq, Decimal("1.0"))
        total += amt * factor
    return total.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def analyze_savings_and_habits(
    user_ctx: dict[str, Any],
    query: dict[str, str],
    *,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Analyze savings rate, expense-to-income ratio, expense growth, savings consistency,
    budget discipline, and recurring expense burden. Safely handles zero income and negative savings.
    """
    ctx = context or load_financial_context(user_ctx, query)
    curr = ctx["curr_totals"]
    prev = ctx["prev_totals"]
    start_d = ctx["start_d"]
    end_d = ctx["end_d"]

    total_income = curr["total_income"]
    total_expenses = curr["total_expenses"]
    net_savings = curr["savings"]

    zero_income = total_income <= ZERO
    negative_savings = net_savings < ZERO
    savings_rate = _pct(net_savings, total_income) if not zero_income else ZERO
    prev_zero_income = prev["total_income"] <= ZERO
    prev_savings_rate = _pct(prev["savings"], prev["total_income"]) if not prev_zero_income else None

    expense_to_income_ratio = _pct(total_expenses, total_income) if not zero_income else None
    expense_growth_pct = (
        _pct_change(total_expenses, prev["total_expenses"]) if prev["total_expenses"] > ZERO else None
    )

    # Monthly savings series & consistency over up to 6 months
    monthly_savings_series = []
    positive_months = 0
    active_months = 0
    for m_row in ctx["monthly_series"]:
        m_inc = _dec(m_row.get("income"))
        m_exp = _dec(m_row.get("expenses"))
        m_sav = (m_inc - m_exp).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
        m_rate = _pct(m_sav, m_inc) if m_inc > ZERO else ZERO
        if m_inc > ZERO or m_exp > ZERO:
            active_months += 1
            if m_sav >= ZERO:
                positive_months += 1
        monthly_savings_series.append(
            {
                "month": str(m_row["bucket_start"]),
                "label": date.fromisoformat(str(m_row["bucket_start"])).strftime("%b %Y"),
                "income": float(m_inc),
                "expenses": float(m_exp),
                "savings": float(m_sav),
                "savings_rate": float(m_rate),
            }
        )

    savings_consistency_pct = (
        _pct(Decimal(positive_months), Decimal(active_months)) if active_months > 0 else ZERO
    )

    # Budget adherence / discipline across user's budgets overlapping or active in period
    tracked_budgets = [
        b
        for b in ctx["budgets"]
        if date.fromisoformat(b["start_date"]) <= end_d and date.fromisoformat(b["end_date"]) >= start_d
    ]
    within_budget_count = sum(1 for b in tracked_budgets if b.get("status") != "exceeded")
    exceeded_budget_count = sum(1 for b in tracked_budgets if b.get("status") == "exceeded")
    budget_adherence_pct = (
        _pct(Decimal(within_budget_count), Decimal(len(tracked_budgets)))
        if tracked_budgets
        else None
    )

    # Recurring expense burden (using recorded recurring-linked expenses in period, or monthly-normalized active schedules)
    recurring_period_exp = sum(
        (t["amount"] for t in ctx["period_expenses"] if t.get("recurring_transaction_id")),
        ZERO,
    )
    monthly_recurring_est = _monthly_equivalent_recurring(ctx["recurring_schedules"])
    span_months = max(Decimal("1"), Decimal(str((end_d - start_d).days + 1)) / Decimal("30"))
    est_period_recurring = (monthly_recurring_est * span_months).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    recurring_basis = recurring_period_exp if recurring_period_exp > ZERO else est_period_recurring
    recurring_burden_pct = (
        min(HUNDRED, _pct(recurring_basis, total_expenses)) if total_expenses > ZERO else ZERO
    )

    observations: list[dict[str, Any]] = []
    if curr["transaction_count"] > 0:
        if zero_income and total_expenses > ZERO:
            observations.append(
                {
                    "dedup_key": f"savings:zero_income:{start_d.isoformat()}:{end_d.isoformat()}",
                    "insight_type": "savings",
                    "priority": "medium",
                    "confidence": 0.96,
                    "title": "Expenses recorded with zero income in this period",
                    "description": (
                        f"You recorded {_inr_text(total_expenses)} in expenses without recorded income between "
                        f"{start_d.isoformat()} and {end_d.isoformat()}."
                    ),
                    "evidence": {
                        "total_income": "0.00",
                        "total_expenses": _fmt(total_expenses),
                        "net_savings": _fmt(net_savings),
                    },
                    "action_url": "/transactions",
                }
            )
        elif negative_savings:
            observations.append(
                {
                    "dedup_key": f"savings:deficit:{start_d.isoformat()}:{end_d.isoformat()}",
                    "insight_type": "savings",
                    "priority": "high",
                    "confidence": 0.97,
                    "title": "Your expenses exceeded your income this period",
                    "description": (
                        f"Expenses of {_inr_text(total_expenses)} exceeded income of {_inr_text(total_income)}, "
                        f"resulting in a net shortfall of {_inr_text(abs(net_savings))}."
                    ),
                    "evidence": {
                        "total_income": _fmt(total_income),
                        "total_expenses": _fmt(total_expenses),
                        "net_savings": _fmt(net_savings),
                        "savings_rate": _fmt(savings_rate),
                    },
                    "action_url": "/analytics",
                }
            )
        elif prev_savings_rate is not None and not prev_zero_income:
            rate_delta = savings_rate - prev_savings_rate
            if rate_delta >= Decimal("2.00"):
                observations.append(
                    {
                        "dedup_key": f"savings:rate_up:{start_d.isoformat()}:{end_d.isoformat()}",
                        "insight_type": "savings",
                        "priority": "informational",
                        "confidence": 0.95,
                        "title": f"Your savings rate improved from {prev_savings_rate}% to {savings_rate}%",
                        "description": (
                            f"Net savings reached {_inr_text(net_savings)} from {_inr_text(total_income)} income "
                            f"({ctx['date_range']['comparison_label']} rate: {prev_savings_rate}%)."
                        ),
                        "evidence": {
                            "previous_savings_rate": float(prev_savings_rate),
                            "current_savings_rate": float(savings_rate),
                            "net_savings": _fmt(net_savings),
                        },
                        "action_url": "/analytics",
                    }
                )
            elif rate_delta <= Decimal("-2.00"):
                observations.append(
                    {
                        "dedup_key": f"savings:rate_down:{start_d.isoformat()}:{end_d.isoformat()}",
                        "insight_type": "savings",
                        "priority": "medium",
                        "confidence": 0.95,
                        "title": f"Your savings rate shifted from {prev_savings_rate}% to {savings_rate}%",
                        "description": (
                            f"Retained savings fell to {_inr_text(net_savings)} ({savings_rate}%) compared with "
                            f"{prev_savings_rate}% {ctx['date_range']['comparison_label']}."
                        ),
                        "evidence": {
                            "previous_savings_rate": float(prev_savings_rate),
                            "current_savings_rate": float(savings_rate),
                            "net_savings": _fmt(net_savings),
                        },
                        "action_url": "/analytics",
                    }
                )

        if recurring_burden_pct > ZERO:
            observations.append(
                {
                    "dedup_key": f"savings:recurring_burden:{start_d.isoformat()}:{end_d.isoformat()}",
                    "insight_type": "savings",
                    "priority": "medium" if recurring_burden_pct >= Decimal("40.00") else "informational",
                    "confidence": 0.90,
                    "title": f"Your recurring expenses account for {recurring_burden_pct}% of period expenses",
                    "description": (
                        f"Fixed/recurring commitments represent {_inr_text(recurring_basis)} against total expenses "
                        f"of {_inr_text(total_expenses)}."
                    ),
                    "evidence": {
                        "recurring_expenses": _fmt(recurring_basis),
                        "total_expenses": _fmt(total_expenses),
                        "recurring_burden_pct": float(recurring_burden_pct),
                    },
                    "action_url": "/recurring",
                }
            )

    return {
        "date_range": ctx["date_range"],
        "insufficient_data": curr["transaction_count"] == 0,
        "disclaimer": "Historical cashflow observations for personal review — not a projection or guarantee of future outcomes.",
        "metrics": {
            "total_income": _fmt(total_income),
            "total_expenses": _fmt(total_expenses),
            "net_savings": _fmt(net_savings),
            "savings_rate": _fmt(savings_rate),
            "previous_savings_rate": _fmt(prev_savings_rate) if prev_savings_rate is not None else None,
            "expense_to_income_ratio": _fmt(expense_to_income_ratio) if expense_to_income_ratio is not None else None,
            "expense_growth_pct": float(expense_growth_pct) if expense_growth_pct is not None else None,
            "savings_consistency_pct": _fmt(savings_consistency_pct),
            "active_months_analyzed": active_months,
            "positive_savings_months": positive_months,
            "budget_adherence_pct": _fmt(budget_adherence_pct) if budget_adherence_pct is not None else None,
            "tracked_budgets_count": len(tracked_budgets),
            "exceeded_budgets_count": exceeded_budget_count,
            "recurring_burden_pct": _fmt(recurring_burden_pct),
            "monthly_recurring_commitment": _fmt(monthly_recurring_est),
            "zero_income": zero_income,
            "negative_savings": negative_savings,
        },
        "monthly_savings_series": monthly_savings_series,
        "observations": observations,
    }
