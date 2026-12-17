from decimal import Decimal
from typing import Any
from app.services.analytics_service import ZERO, _dec, _fmt, _pct
from app.services.insights.context_loader import load_financial_context

HEALTH_DISCLAIMER = (
    "Transparent rule-based ledger indicator for personal awareness only — not a credit score, "
    "creditworthiness rating, or professional financial assessment."
)


def _clamp(val: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, val))


def _compute_component_scores(
    *,
    income: Decimal,
    expenses: Decimal,
    budget_adherence_pct: Decimal | None,
    tracked_budgets_count: int,
    recurring_burden_pct: Decimal,
    savings_consistency_pct: Decimal,
    active_months_count: int,
) -> dict[str, Any]:
    # 1. Savings Rate (30 pts max): 30%+ -> 30 pts, 0%..30% -> linear, <=0% -> 0 pts
    sav = income - expenses
    if income > ZERO:
        sav_rate = float(_pct(sav, income))
        sav_pts = round(30.0 * _clamp(sav_rate / 30.0, 0.0, 1.0), 1)
    else:
        sav_rate = 0.0
        sav_pts = 0.0

    # 2. Expense-to-Income Ratio (20 pts max): <=60% -> 20 pts, 60%..100% -> 20..0, >=100% -> 0
    if income > ZERO:
        eti_ratio = float(_pct(expenses, income))
        if eti_ratio <= 60.0:
            eti_pts = 20.0
        elif eti_ratio >= 100.0:
            eti_pts = 0.0
        else:
            eti_pts = round(20.0 * ((100.0 - eti_ratio) / 40.0), 1)
    else:
        eti_ratio = None
        eti_pts = 0.0

    # 3. Budget Adherence (20 pts max): based on % within cap (neutral 12/20 if user has not set budgets)
    if tracked_budgets_count > 0 and budget_adherence_pct is not None:
        adh_val = float(budget_adherence_pct)
        budget_pts = round(20.0 * _clamp(adh_val / 100.0, 0.0, 1.0), 1)
    else:
        adh_val = None
        budget_pts = 12.0

    # 4. Recurring Expense Burden (15 pts max): <=25% -> 15 pts, 25%..75% -> 15..0, >75% -> 0
    rec_val = float(recurring_burden_pct)
    if rec_val <= 25.0:
        rec_pts = 15.0
    elif rec_val >= 75.0:
        rec_pts = 0.0
    else:
        rec_pts = round(15.0 * ((75.0 - rec_val) / 50.0), 1)

    # 5. Spending & Savings Consistency (15 pts max)
    if active_months_count > 0:
        cons_val = float(savings_consistency_pct)
        cons_pts = round(15.0 * _clamp(cons_val / 100.0, 0.0, 1.0), 1)
    else:
        cons_val = 0.0
        cons_pts = 7.5

    total_score = int(round(_clamp(sav_pts + eti_pts + budget_pts + rec_pts + cons_pts, 0.0, 100.0)))

    if total_score >= 80:
        band = "Strong"
    elif total_score >= 60:
        band = "Steady"
    elif total_score >= 40:
        band = "Needs Attention"
    else:
        band = "Strained"

    return {
        "score": total_score,
        "band": band,
        "components": [
            {
                "key": "savings_rate",
                "label": "Savings Rate",
                "score": sav_pts,
                "max_score": 30.0,
                "observed_value": f"{sav_rate:.2f}%",
                "explanation": "Full 30 pts at >= 30% net savings rate; scales linearly from 0% to 30%.",
            },
            {
                "key": "expense_to_income",
                "label": "Expense-to-Income Ratio",
                "score": eti_pts,
                "max_score": 20.0,
                "observed_value": f"{eti_ratio:.2f}%" if eti_ratio is not None else "No income recorded",
                "explanation": "Full 20 pts when expenses stay <= 60% of income; 0 pts at >= 100%.",
            },
            {
                "key": "budget_adherence",
                "label": "Budget Adherence",
                "score": budget_pts,
                "max_score": 20.0,
                "observed_value": f"{adh_val:.2f}%" if adh_val is not None else "No active budgets (neutral baseline)",
                "explanation": "Share of tracked budgets remaining within 100% of allocated limit.",
            },
            {
                "key": "recurring_burden",
                "label": "Recurring Expense Burden",
                "score": rec_pts,
                "max_score": 15.0,
                "observed_value": f"{rec_val:.2f}%",
                "explanation": "Full 15 pts when fixed recurring commitments stay <= 25% of expenses.",
            },
            {
                "key": "spending_consistency",
                "label": "Savings Consistency",
                "score": cons_pts,
                "max_score": 15.0,
                "observed_value": f"{cons_val:.2f}%",
                "explanation": "Share of active recent months ending with non-negative net cashflow.",
            },
        ],
    }


def calculate_financial_health(
    user_ctx: dict[str, Any],
    query: dict[str, str],
    *,
    context: dict[str, Any] | None = None,
    savings_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Calculate transparent, evidence-backed 0-100 Financial Health Indicator ONLY
    when sufficient transaction history exists (income > 0 or >= 5 recorded transactions).
    """
    ctx = context or load_financial_context(user_ctx, query)
    curr = ctx["curr_totals"]
    prev = ctx["prev_totals"]

    if savings_result is None:
        from app.services.insights.savings_analyzer import analyze_savings_and_habits
        savings_result = analyze_savings_and_habits(user_ctx, query, context=ctx)

    sav_m = savings_result["metrics"]

    has_sufficient_data = curr["transaction_count"] >= 3 and (
        curr["total_income"] > ZERO or curr["transaction_count"] >= 5
    )
    if not has_sufficient_data:
        return {
            "date_range": ctx["date_range"],
            "available": False,
            "insufficient_data": True,
            "score": None,
            "previous_score": None,
            "score_delta": None,
            "band": "Insufficient Data",
            "reason": "Record at least 3 transactions with income (or 5+ ledger entries) to compute a transparent health breakdown.",
            "disclaimer": HEALTH_DISCLAIMER,
            "components": [],
        }

    current_calc = _compute_component_scores(
        income=curr["total_income"],
        expenses=curr["total_expenses"],
        budget_adherence_pct=(
            _dec(sav_m["budget_adherence_pct"]) if sav_m.get("budget_adherence_pct") is not None else None
        ),
        tracked_budgets_count=int(sav_m.get("tracked_budgets_count") or 0),
        recurring_burden_pct=_dec(sav_m.get("recurring_burden_pct")),
        savings_consistency_pct=_dec(sav_m.get("savings_consistency_pct")),
        active_months_count=int(sav_m.get("active_months_analyzed") or 0),
    )

    previous_score = None
    score_delta = None
    if prev["transaction_count"] >= 3 and prev["total_income"] > ZERO:
        prev_calc = _compute_component_scores(
            income=prev["total_income"],
            expenses=prev["total_expenses"],
            budget_adherence_pct=(
                _dec(sav_m["budget_adherence_pct"]) if sav_m.get("budget_adherence_pct") is not None else None
            ),
            tracked_budgets_count=int(sav_m.get("tracked_budgets_count") or 0),
            recurring_burden_pct=_dec(sav_m.get("recurring_burden_pct")),
            savings_consistency_pct=_dec(sav_m.get("savings_consistency_pct")),
            active_months_count=int(sav_m.get("active_months_analyzed") or 0),
        )
        previous_score = prev_calc["score"]
        score_delta = current_calc["score"] - previous_score

    return {
        "date_range": ctx["date_range"],
        "available": True,
        "insufficient_data": False,
        "score": current_calc["score"],
        "previous_score": previous_score,
        "score_delta": score_delta,
        "band": current_calc["band"],
        "formula_summary": (
            "Weighted 100-point rule formula: Savings Rate (30) + Expense-to-Income Ratio (20) + "
            "Budget Adherence (20) + Recurring Burden (15) + Savings Consistency (15)."
        ),
        "disclaimer": HEALTH_DISCLAIMER,
        "components": current_calc["components"],
    }
