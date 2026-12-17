import logging
from flask import Blueprint, g, request
from app.extensions import limiter
from app.middleware.authentication import require_auth
from app.services.insights import (
    dismiss_insight,
    get_anomalies,
    get_financial_health,
    get_insights_overview,
    get_recommendations,
    get_savings_analysis,
    get_spending_patterns,
    mark_insight_read,
)
from app.utils.responses import error_response, success_response
from app.utils.supabase_rest import SupabaseRestError

logger = logging.getLogger("fintrace.insights.routes")
insights_bp = Blueprint("insights", __name__)


def _run_insight(handler, *args):
    try:
        data = handler(g.current_user, request.args.to_dict(), *args)
        return success_response(data=data)
    except SupabaseRestError as exc:
        if exc.status_code >= 500:
            logger.warning("Insights route error: %s", exc.code)
        return error_response(
            code=exc.code,
            message=exc.message,
            status_code=exc.status_code,
            details=exc.details,
        )


@insights_bp.get("/api/insights")
@require_auth
def get_insights():
    return _run_insight(get_insights_overview)


@insights_bp.get("/api/insights/spending-patterns")
@require_auth
def get_insights_spending_patterns():
    return _run_insight(get_spending_patterns)


@insights_bp.get("/api/insights/anomalies")
@require_auth
def get_insights_anomalies():
    return _run_insight(get_anomalies)


@insights_bp.get("/api/insights/savings-analysis")
@require_auth
def get_insights_savings_analysis():
    return _run_insight(get_savings_analysis)


@insights_bp.get("/api/insights/recommendations")
@require_auth
def get_insights_recommendations():
    return _run_insight(get_recommendations)


@insights_bp.get("/api/insights/financial-health")
@require_auth
def get_insights_financial_health():
    return _run_insight(get_financial_health)


@insights_bp.patch("/api/insights/<insight_id>/read")
@require_auth
@limiter.limit("60 per minute")
def patch_insight_read(insight_id: str):
    try:
        data = mark_insight_read(g.current_user, insight_id)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@insights_bp.patch("/api/insights/<insight_id>/dismiss")
@require_auth
@limiter.limit("60 per minute")
def patch_insight_dismiss(insight_id: str):
    try:
        data = dismiss_insight(g.current_user, insight_id)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)
