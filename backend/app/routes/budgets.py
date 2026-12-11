import logging
from flask import Blueprint, g, request
from pydantic import ValidationError
from app.extensions import limiter
from app.middleware.authentication import require_auth
from app.schemas.budget import (
    BudgetAlertPreferenceSchema,
    BudgetCreateSchema,
    BudgetUpdateSchema,
)
from app.services.budget_service import (
    create_budget,
    delete_budget,
    get_budget_by_id,
    get_budget_progress,
    get_budgets_summary,
    list_budget_alerts,
    list_budgets,
    mark_all_budget_alerts_read,
    mark_budget_alert_read,
    update_budget,
    update_budget_alert_preferences,
)
from app.utils.responses import error_response, success_response
from app.utils.supabase_rest import SupabaseRestError

logger = logging.getLogger("fintrace.budgets.routes")
budgets_bp = Blueprint("budgets", __name__)


def _validation_error_response(exc: ValidationError):
    details = {}
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", [])) or "body"
        details.setdefault(loc, []).append(err.get("msg", "Invalid value."))
    return error_response(
        code="VALIDATION_ERROR",
        message="Invalid budget request payload.",
        status_code=400,
        details=details,
    )


@budgets_bp.get("/api/budgets/summary")
@require_auth
def get_summary():
    try:
        data = get_budgets_summary(g.current_user, request.args.to_dict())
        return success_response(data=data)
    except SupabaseRestError as exc:
        if exc.status_code >= 500:
            logger.warning("GET /api/budgets/summary failed: %s (%s)", exc.code, exc.message)
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@budgets_bp.get("/api/budgets/alerts")
@require_auth
def get_alerts():
    try:
        data, meta = list_budget_alerts(g.current_user, request.args.to_dict())
        return success_response(data=data, meta=meta)
    except SupabaseRestError as exc:
        if exc.status_code >= 500:
            logger.warning("GET /api/budgets/alerts failed: %s (%s)", exc.code, exc.message)
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@budgets_bp.patch("/api/budgets/alerts/preferences")
@require_auth
@limiter.limit("30 per minute")
def patch_alert_preferences():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)
    try:
        schema = BudgetAlertPreferenceSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)

    try:
        data = update_budget_alert_preferences(g.current_user, schema.budget_alerts_enabled)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@budgets_bp.post("/api/budgets/alerts/read-all")
@require_auth
def read_all_alerts():
    try:
        data = mark_all_budget_alerts_read(g.current_user)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@budgets_bp.patch("/api/budgets/alerts/<alert_id>/read")
@require_auth
def read_alert(alert_id: str):
    try:
        data = mark_budget_alert_read(g.current_user, alert_id)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@budgets_bp.get("/api/budgets")
@require_auth
def get_budgets():
    try:
        items, meta = list_budgets(g.current_user, request.args.to_dict())
        return success_response(data=items, meta=meta)
    except SupabaseRestError as exc:
        if exc.status_code >= 500:
            logger.warning("GET /api/budgets failed: %s (%s)", exc.code, exc.message)
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@budgets_bp.get("/api/budgets/<budget_id>")
@require_auth
def get_single_budget(budget_id: str):
    try:
        item = get_budget_by_id(g.current_user, budget_id)
        return success_response(data=item)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@budgets_bp.get("/api/budgets/<budget_id>/progress")
@require_auth
def get_single_budget_progress(budget_id: str):
    try:
        data = get_budget_progress(g.current_user, budget_id)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@budgets_bp.post("/api/budgets")
@require_auth
@limiter.limit("40 per minute")
def post_budget():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)
    try:
        schema = BudgetCreateSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)

    try:
        created = create_budget(g.current_user, schema)
        return success_response(data=created, status_code=201)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@budgets_bp.patch("/api/budgets/<budget_id>")
@require_auth
@limiter.limit("60 per minute")
def patch_budget(budget_id: str):
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)
    try:
        schema = BudgetUpdateSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)

    try:
        updated = update_budget(g.current_user, budget_id, schema)
        return success_response(data=updated)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@budgets_bp.delete("/api/budgets/<budget_id>")
@require_auth
@limiter.limit("40 per minute")
def remove_budget(budget_id: str):
    try:
        result = delete_budget(g.current_user, budget_id)
        return success_response(data=result)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)
