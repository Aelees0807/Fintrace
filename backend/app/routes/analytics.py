import logging
from flask import Blueprint, g, request
from app.middleware.authentication import require_auth
from app.services.analytics_service import (
    get_analytics_summary,
    get_category_breakdown,
    get_channel_breakdown,
    get_financial_insights,
    get_income_expense_trend,
    get_payment_method_breakdown,
    get_savings_trend,
)
from app.utils.responses import error_response, success_response
from app.utils.supabase_rest import SupabaseRestError

logger = logging.getLogger("fintrace.analytics.routes")
analytics_bp = Blueprint("analytics", __name__)


def _run_analytics(handler, *args, **kwargs):
    try:
        data = handler(g.current_user, request.args.to_dict(), *args, **kwargs)
        return success_response(data=data)
    except SupabaseRestError as exc:
        if exc.status_code >= 500:
            logger.warning("Analytics route error: %s (%s)", exc.code, exc.message)
        return error_response(
            code=exc.code,
            message=exc.message,
            status_code=exc.status_code,
            details=exc.details,
        )


@analytics_bp.get("/api/analytics/summary")
@require_auth
def analytics_summary():
    return _run_analytics(get_analytics_summary)


@analytics_bp.get("/api/analytics/income-expense-trend")
@require_auth
def analytics_income_expense_trend():
    return _run_analytics(get_income_expense_trend)


@analytics_bp.get("/api/analytics/category-breakdown")
@require_auth
def analytics_category_breakdown():
    return _run_analytics(get_category_breakdown)


@analytics_bp.get("/api/analytics/income-category-breakdown")
@require_auth
def analytics_income_category_breakdown():
    return _run_analytics(get_category_breakdown, forced_type="income")


@analytics_bp.get("/api/analytics/payment-method-breakdown")
@require_auth
def analytics_payment_method_breakdown():
    return _run_analytics(get_payment_method_breakdown)


@analytics_bp.get("/api/analytics/channel-breakdown")
@require_auth
def analytics_channel_breakdown():
    return _run_analytics(get_channel_breakdown)


@analytics_bp.get("/api/analytics/savings-trend")
@require_auth
def analytics_savings_trend():
    return _run_analytics(get_savings_trend)


@analytics_bp.get("/api/analytics/insights")
@require_auth
def analytics_insights():
    return _run_analytics(get_financial_insights)
