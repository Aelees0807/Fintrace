import logging
from flask import Blueprint, g, request
from pydantic import ValidationError
from app.extensions import limiter
from app.middleware.authentication import require_auth
from app.schemas.category import (
    CategoryCreateSchema,
    CategoryDeleteReassignSchema,
    CategoryUpdateSchema,
)
from app.services.category_service import (
    create_category,
    delete_category,
    list_categories,
    update_category,
)
from app.utils.responses import error_response, success_response
from app.utils.supabase_rest import SupabaseRestError

categories_bp = Blueprint("categories", __name__)
logger = logging.getLogger("fintrace.categories")


def _format_pydantic_errors(exc: ValidationError) -> dict[str, list[str]]:
    details: dict[str, list[str]] = {}
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", [])) or "body"
        details.setdefault(loc, []).append(err.get("msg", "Invalid value."))
    return details


@categories_bp.get("/api/categories")
@require_auth
def get_categories():
    type_filter = request.args.get("type") or None
    try:
        items = list_categories(g.current_user, type_filter=type_filter)
        return success_response(data=items)
    except SupabaseRestError as exc:
        logger.warning("GET /api/categories failed: %s (%s)", exc.code, exc.message)
        return error_response(exc.code, exc.message, exc.status_code, exc.details)


@categories_bp.post("/api/categories")
@require_auth
@limiter.limit("30 per minute")
def post_category():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response("INVALID_JSON", "Request body must be a valid JSON object.", 400)

    try:
        validated = CategoryCreateSchema.model_validate(payload)
    except ValidationError as exc:
        return error_response(
            "VALIDATION_ERROR",
            "Invalid category payload.",
            400,
            details=_format_pydantic_errors(exc),
        )

    try:
        created = create_category(g.current_user, validated)
        return success_response(data=created, status_code=201)
    except SupabaseRestError as exc:
        logger.warning("GET /api/categories failed: %s (%s)", exc.code, exc.message)
        return error_response(exc.code, exc.message, exc.status_code, exc.details)


@categories_bp.patch("/api/categories/<uuid:category_id>")
@require_auth
@limiter.limit("30 per minute")
def patch_category(category_id):
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response("INVALID_JSON", "Request body must be a valid JSON object.", 400)

    try:
        validated = CategoryUpdateSchema.model_validate(payload)
    except ValidationError as exc:
        return error_response(
            "VALIDATION_ERROR",
            "Invalid category update payload.",
            400,
            details=_format_pydantic_errors(exc),
        )

    try:
        updated = update_category(g.current_user, str(category_id), validated)
        return success_response(data=updated)
    except SupabaseRestError as exc:
        logger.warning("GET /api/categories failed: %s (%s)", exc.code, exc.message)
        return error_response(exc.code, exc.message, exc.status_code, exc.details)


@categories_bp.delete("/api/categories/<uuid:category_id>")
@require_auth
@limiter.limit("30 per minute")
def remove_category(category_id):
    reassign_to = request.args.get("reassign_to")
    if reassign_to is None:
        body = request.get_json(silent=True)
        if isinstance(body, dict) and "reassign_to" in body:
            try:
                validated = CategoryDeleteReassignSchema.model_validate(body)
                reassign_to = validated.reassign_to
            except ValidationError as exc:
                return error_response(
                    "VALIDATION_ERROR",
                    "Invalid reassignment category ID.",
                    400,
                    details=_format_pydantic_errors(exc),
                )
    else:
        try:
            validated = CategoryDeleteReassignSchema.model_validate({"reassign_to": reassign_to})
            reassign_to = validated.reassign_to
        except ValidationError as exc:
            return error_response(
                "VALIDATION_ERROR",
                "Invalid reassignment category ID.",
                400,
                details=_format_pydantic_errors(exc),
            )

    try:
        result = delete_category(g.current_user, str(category_id), reassign_to=reassign_to)
        return success_response(data=result)
    except SupabaseRestError as exc:
        logger.warning("GET /api/categories failed: %s (%s)", exc.code, exc.message)
        return error_response(exc.code, exc.message, exc.status_code, exc.details)
