from decimal import Decimal
import math
from statistics import median
from typing import Any
from app.services.analytics_service import ZERO, _fmt, _inr_text
from app.services.insights.context_loader import load_financial_context

MIN_CATEGORY_HISTORY_COUNT = 5
MIN_ABSOLUTE_EXCESS_INR = Decimal("500.00")


def _quantile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    low = math.floor(pos)
    high = math.ceil(pos)
    if low == high:
        return sorted_vals[low]
    return sorted_vals[low] + (sorted_vals[high] - sorted_vals[low]) * (pos - low)


def detect_spending_anomalies(
    user_ctx: dict[str, Any],
    query: dict[str, str],
    *,
    context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Transparent, explainable anomaly detection over the user's own historical ledger:
    - Per-category transaction spikes using IQR + Median multiple + Z-score fallback
      (requires >= 5 historical items in the same category; skips scheduled recurring bills;
      never compares unrelated categories; never labels transactions fraudulent).
    - Weekly spending period spikes using trailing weekly median + IQR.
    """
    ctx = context or load_financial_context(user_ctx, query)
    hist_expenses = ctx["hist_expenses"]
    period_expenses = ctx["period_expenses"]
    start_d = ctx["start_d"]
    end_d = ctx["end_d"]

    if len(hist_expenses) < MIN_CATEGORY_HISTORY_COUNT:
        return {
            "date_range": ctx["date_range"],
            "insufficient_data": True,
            "minimum_required_transactions": MIN_CATEGORY_HISTORY_COUNT,
            "evaluated_transactions": len(period_expenses),
            "anomalies": [],
            "weekly_spikes": [],
            "category_deviations": [],
        }

    # Group history strictly by category_id so unrelated categories (e.g., Rent vs Coffee) never skew each other
    by_category: dict[str, list[dict[str, Any]]] = {}
    for txn in hist_expenses:
        by_category.setdefault(txn["category_id"], []).append(txn)

    anomalies: list[dict[str, Any]] = []
    category_deviations: list[dict[str, Any]] = []

    for cid, cat_txns in by_category.items():
        if len(cat_txns) < MIN_CATEGORY_HISTORY_COUNT:
            continue

        cat_name = cat_txns[0]["category_name"]
        for candidate in cat_txns:
            if not (start_d <= candidate["transaction_date"] <= end_d):
                continue

            # Exclude scheduled recurring bill executions from single-transaction surprise alerts
            if candidate.get("recurring_transaction_id"):
                continue

            baseline = [float(t["amount"]) for t in cat_txns if t["id"] != candidate["id"]]
            if len(baseline) < MIN_CATEGORY_HISTORY_COUNT - 1:
                continue

            sorted_base = sorted(baseline)
            med = median(sorted_base)
            q1 = _quantile(sorted_base, 0.25)
            q3 = _quantile(sorted_base, 0.75)
            iqr = q3 - q1
            mean_val = sum(sorted_base) / len(sorted_base)
            variance = sum((x - mean_val) ** 2 for x in sorted_base) / len(sorted_base)
            std_dev = math.sqrt(variance)

            cand_val = float(candidate["amount"])
            iqr_fence = (q3 + 1.5 * iqr) if iqr > 0 else (med * 2.5)
            z_score = ((cand_val - mean_val) / std_dev) if std_dev > 0 else 0.0
            median_multiple = (cand_val / med) if med > 0 else 0.0
            abs_excess = candidate["amount"] - Decimal(f"{med:.2f}")

            # Require both statistical fence breach AND practical significance (>=1.8x median and >=₹500 excess)
            if cand_val > iqr_fence and median_multiple >= 1.8 and abs_excess >= MIN_ABSOLUTE_EXCESS_INR:
                if median_multiple >= 3.5 or z_score >= 3.0:
                    severity = "critical"
                    confidence = 0.93
                elif median_multiple >= 2.5 or z_score >= 2.2:
                    severity = "high"
                    confidence = 0.86
                else:
                    severity = "medium"
                    confidence = 0.76

                anomalies.append(
                    {
                        "dedup_key": f"anomaly:txn:{candidate['id']}",
                        "insight_type": "anomaly",
                        "kind": "transaction_spike",
                        "severity": severity,
                        "priority": severity,
                        "confidence": confidence,
                        "related_transaction_id": candidate["id"],
                        "related_category_id": cid,
                        "title": f"Your {cat_name} expense ({candidate['title']}) is unusually high compared with your recent history",
                        "description": (
                            f"This transaction of {_inr_text(candidate['amount'])} is {median_multiple:.1f}x larger than your "
                            f"typical {cat_name} median of {_inr_text(Decimal(f'{med:.2f}'))} across {len(baseline)} prior transactions."
                        ),
                        "evidence": {
                            "transaction_id": candidate["id"],
                            "transaction_title": candidate["title"],
                            "transaction_date": candidate["transaction_date"].isoformat(),
                            "amount": _fmt(candidate["amount"]),
                            "category_name": cat_name,
                            "category_median": f"{med:.2f}",
                            "iqr_upper_fence": f"{iqr_fence:.2f}",
                            "median_multiple": round(median_multiple, 2),
                            "z_score": round(z_score, 2),
                            "baseline_sample_size": len(baseline),
                        },
                        "action_url": f"/transactions?category_id={cid}",
                    }
                )

        # Category-level monthly deviation vs baseline average
        in_period_sum = sum((t["amount"] for t in cat_txns if start_d <= t["transaction_date"] <= end_d), ZERO)
        prior_txns = [t for t in cat_txns if t["transaction_date"] < start_d]
        if len(prior_txns) >= 3 and in_period_sum > ZERO:
            prior_months = max(1, len({(t["transaction_date"].year, t["transaction_date"].month) for t in prior_txns}))
            avg_prior_monthly = sum((t["amount"] for t in prior_txns), ZERO) / Decimal(prior_months)
            if avg_prior_monthly > ZERO:
                ratio = float(in_period_sum / avg_prior_monthly)
                if ratio >= 1.5 and (in_period_sum - avg_prior_monthly) >= MIN_ABSOLUTE_EXCESS_INR:
                    category_deviations.append(
                        {
                            "category_id": cid,
                            "category_name": cat_name,
                            "period_amount": _fmt(in_period_sum),
                            "historical_monthly_avg": _fmt(avg_prior_monthly),
                            "multiple": round(ratio, 2),
                            "explanation": (
                                f"{cat_name} spending ({_inr_text(in_period_sum)}) is {ratio:.1f}x its recent monthly average "
                                f"of {_inr_text(avg_prior_monthly)}."
                            ),
                        }
                    )

    # Weekly period spike detection (requires >= 4 active weeks)
    weekly_vals = [float(Decimal(str(w.get("expenses") or "0.00"))) for w in ctx["weekly_series"]]
    weekly_spikes: list[dict[str, Any]] = []
    if len([v for v in weekly_vals if v > 0]) >= 4:
        active_w = sorted([v for v in weekly_vals if v > 0])
        w_med = median(active_w)
        w_q1 = _quantile(active_w, 0.25)
        w_q3 = _quantile(active_w, 0.75)
        w_fence = max(w_q3 + 1.5 * (w_q3 - w_q1), w_med * 1.6)
        for w_row in ctx["weekly_series"]:
            w_exp = float(Decimal(str(w_row.get("expenses") or "0.00")))
            w_date = str(w_row["bucket_start"])
            if w_exp > w_fence and (Decimal(str(w_exp)) - Decimal(f"{w_med:.2f}")) >= MIN_ABSOLUTE_EXCESS_INR:
                weekly_spikes.append(
                    {
                        "dedup_key": f"anomaly:week:{w_date}",
                        "insight_type": "anomaly",
                        "kind": "weekly_spike",
                        "severity": "medium",
                        "priority": "medium",
                        "confidence": 0.80,
                        "week_start": w_date,
                        "title": "Your weekly expenses are higher than your recent average",
                        "description": (
                            f"Week starting {w_date} recorded {_inr_text(Decimal(f'{w_exp:.2f}'))} vs your recent "
                            f"weekly median of {_inr_text(Decimal(f'{w_med:.2f}'))}."
                        ),
                        "evidence": {
                            "week_start": w_date,
                            "week_expenses": f"{w_exp:.2f}",
                            "weekly_median": f"{w_med:.2f}",
                            "threshold_fence": f"{w_fence:.2f}",
                        },
                        "action_url": "/analytics",
                    }
                )

    anomalies.sort(key=lambda a: Decimal(a["evidence"]["amount"]), reverse=True)
    return {
        "date_range": ctx["date_range"],
        "insufficient_data": False,
        "evaluated_transactions": len(period_expenses),
        "anomalies": anomalies,
        "weekly_spikes": weekly_spikes,
        "category_deviations": category_deviations,
    }
