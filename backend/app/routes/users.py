from flask import Blueprint, g, request
from pydantic import ValidationError
from app.extensions import limiter
from app.middleware.authentication import require_auth
from app.services.auth_service import (
    ProfileUpdateSchema,
    SupabaseProfileError,
    get_current_user_profile,
    update_current_user_profile,
)
from app.utils.responses import error_response, success_response

users_bp = Blueprint("users", __name__)


@users_bp.get("/api/users/me")
@require_auth
def get_me():
    try:
        profile = get_current_user_profile(g.current_user)
        return success_response(data=profile)
    except SupabaseProfileError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code)


@users_bp.patch("/api/users/me")
@require_auth
@limiter.limit("30 per minute")
def patch_me():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(
            code="INVALID_JSON",
            message="Request body must be a valid JSON object.",
            status_code=400,
        )

    try:
        validated = ProfileUpdateSchema.model_validate(payload)
    except ValidationError as exc:
        details = {}
        for err in exc.errors():
            loc = ".".join(str(x) for x in err.get("loc", [])) or "body"
            details.setdefault(loc, []).append(err.get("msg", "Invalid value."))
        return error_response(
            code="VALIDATION_ERROR",
            message="Invalid or forbidden profile update fields.",
            status_code=400,
            details=details,
        )

    updates = validated.model_dump(exclude_unset=True)
    try:
        updated_profile = update_current_user_profile(g.current_user, updates)
        return success_response(data=updated_profile)
    except SupabaseProfileError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code)
