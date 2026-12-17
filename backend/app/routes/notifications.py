import logging
from flask import Blueprint, g, request
from pydantic import ValidationError
from app.extensions import limiter
from app.middleware.authentication import require_auth
from app.schemas.notification import (
    NotificationPreferencesUpdateSchema,
    NotificationTestSchema,
)
from app.services.notification_service import (
    clear_read_notifications,
    delete_notification,
    get_notification_preferences,
    get_unread_count,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    send_test_notification,
    update_notification_preferences,
)
from app.utils.responses import error_response, success_response
from app.utils.supabase_rest import SupabaseRestError

logger = logging.getLogger("fintrace.notifications.routes")
notifications_bp = Blueprint("notifications", __name__)


def _validation_error_response(exc: ValidationError):
    details: dict[str, list[str]] = {}
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", [])) or "body"
        details.setdefault(loc, []).append(err.get("msg", "Invalid value."))
    return error_response(
        code="VALIDATION_ERROR",
        message="Invalid notification request payload.",
        status_code=400,
        details=details,
    )


@notifications_bp.get("/api/notifications")
@require_auth
def get_notifications():
    try:
        data, meta = list_notifications(g.current_user, request.args.to_dict())
        return success_response(data=data, meta=meta)
    except SupabaseRestError as exc:
        if exc.status_code >= 500:
            logger.warning("GET /api/notifications failed: %s", exc.code)
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@notifications_bp.get("/api/notifications/unread-count")
@require_auth
def get_notifications_unread_count():
    try:
        data = get_unread_count(g.current_user)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@notifications_bp.patch("/api/notifications/read-all")
@require_auth
@limiter.limit("30 per minute")
def patch_read_all_notifications():
    try:
        data = mark_all_notifications_read(g.current_user)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@notifications_bp.patch("/api/notifications/<notification_id>/read")
@require_auth
def patch_read_single_notification(notification_id: str):
    try:
        data = mark_notification_read(g.current_user, notification_id)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@notifications_bp.delete("/api/notifications/read")
@require_auth
@limiter.limit("20 per minute")
def remove_read_notifications():
    try:
        data = clear_read_notifications(g.current_user)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@notifications_bp.delete("/api/notifications/<notification_id>")
@require_auth
def remove_single_notification(notification_id: str):
    try:
        data = delete_notification(g.current_user, notification_id)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@notifications_bp.get("/api/notifications/preferences")
@require_auth
def get_preferences():
    try:
        data = get_notification_preferences(g.current_user)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@notifications_bp.patch("/api/notifications/preferences")
@require_auth
@limiter.limit("30 per minute")
def patch_preferences():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)
    try:
        schema = NotificationPreferencesUpdateSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)

    try:
        data = update_notification_preferences(g.current_user, schema)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@notifications_bp.post("/api/notifications/test")
@require_auth
@limiter.limit("5 per minute")
def post_test_notification():
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a JSON object.", status_code=400)
    try:
        schema = NotificationTestSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)

    try:
        data = send_test_notification(
            g.current_user,
            channel=schema.channel,
            category=schema.category,
        )
        return success_response(data=data, status_code=201)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)
