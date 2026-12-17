import logging
from flask import Blueprint, g, request
from pydantic import ValidationError
from app.extensions import limiter
from app.middleware.authentication import require_auth
from app.schemas.security import OtpRequestSchema, OtpVerifySchema
from app.services.security_service import (
    get_deletion_status,
    request_otp_challenge,
    verify_otp_challenge,
)
from app.utils.responses import error_response, success_response
from app.utils.supabase_rest import SupabaseRestError

logger = logging.getLogger("fintrace.security.routes")
security_bp = Blueprint("security", __name__)


def _validation_error_response(exc: ValidationError, message: str = "Invalid security request payload."):
    details: dict[str, list[str]] = {}
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", [])) or "body"
        details.setdefault(loc, []).append(err.get("msg", "Invalid value."))
    return error_response(
        code="VALIDATION_ERROR",
        message=message,
        status_code=400,
        details=details,
    )


@security_bp.post("/api/security/otp/request")
@require_auth
@limiter.limit("10 per minute")
def post_request_otp():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)

    try:
        validated = OtpRequestSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc, "Invalid OTP request payload.")

    try:
        result = request_otp_challenge(g.current_user, purpose=validated.purpose)
        return success_response(data=result, status_code=201)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@security_bp.post("/api/security/otp/verify")
@require_auth
@limiter.limit("20 per minute")
def post_verify_otp():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)

    try:
        validated = OtpVerifySchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc, "OTP must be a valid 6-digit code paired with a valid challenge.")

    try:
        result = verify_otp_challenge(
            g.current_user,
            challenge_id=validated.challenge_id,
            otp_code=validated.otp,
            purpose=validated.purpose,
        )
        return success_response(data=result)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@security_bp.get("/api/security/deletion-status")
@require_auth
def get_security_deletion_status():
    try:
        result = get_deletion_status(g.current_user)
        return success_response(data=result)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)
