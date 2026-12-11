import logging
from flask import Blueprint, g, request
from pydantic import ValidationError
from app.extensions import limiter
from app.middleware.authentication import require_auth
from app.schemas.recurring_transaction import (
    OccurrenceConfirmSchema,
    OccurrencePostponeSchema,
    OccurrenceSkipSchema,
    RecurringTransactionCreateSchema,
    RecurringTransactionUpdateSchema,
    ReminderPreferenceSchema,
)
from app.services.recurring_service import (
    cancel_recurring_transaction,
    confirm_recurring_occurrence,
    create_recurring_transaction,
    delete_recurring_transaction,
    get_recurring_calendar,
    get_recurring_transaction_by_id,
    get_upcoming_recurring,
    list_recurring_occurrences,
    list_recurring_reminders,
    list_recurring_transactions,
    mark_all_recurring_reminders_read,
    mark_recurring_reminder_read,
    pause_recurring_transaction,
    postpone_recurring_occurrence,
    resume_recurring_transaction,
    skip_recurring_occurrence,
    update_recurring_reminder_preferences,
    update_recurring_transaction,
)
from app.utils.responses import error_response, success_response
from app.utils.supabase_rest import SupabaseRestError

logger = logging.getLogger("fintrace.recurring.routes")
recurring_bp = Blueprint("recurring_transactions", __name__)


def _validation_error_response(exc: ValidationError):
    details = {}
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", [])) or "body"
        details.setdefault(loc, []).append(err.get("msg", "Invalid value."))
    return error_response(
        code="VALIDATION_ERROR",
        message="Invalid recurring transaction request payload.",
        status_code=400,
        details=details,
    )


@recurring_bp.get("/api/recurring-transactions/upcoming")
@require_auth
def get_upcoming():
    try:
        data = get_upcoming_recurring(g.current_user, request.args.to_dict())
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.get("/api/recurring-transactions/calendar")
@require_auth
def get_calendar():
    try:
        data = get_recurring_calendar(g.current_user, request.args.to_dict())
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.get("/api/recurring-transactions/reminders")
@require_auth
def get_reminders():
    try:
        data, meta = list_recurring_reminders(g.current_user, request.args.to_dict())
        return success_response(data=data, meta=meta)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.patch("/api/recurring-transactions/reminders/preferences")
@require_auth
@limiter.limit("30 per minute")
def patch_reminder_prefs():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)
    try:
        schema = ReminderPreferenceSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)
    try:
        data = update_recurring_reminder_preferences(g.current_user, schema.recurring_reminders_enabled)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.post("/api/recurring-transactions/reminders/read-all")
@require_auth
def read_all_reminders():
    try:
        data = mark_all_recurring_reminders_read(g.current_user)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.patch("/api/recurring-transactions/reminders/<reminder_id>/read")
@require_auth
def read_reminder(reminder_id: str):
    try:
        data = mark_recurring_reminder_read(g.current_user, reminder_id)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.get("/api/recurring-transactions")
@require_auth
def list_schedules():
    try:
        items, meta = list_recurring_transactions(g.current_user, request.args.to_dict())
        return success_response(data=items, meta=meta)
    except SupabaseRestError as exc:
        if exc.status_code >= 500:
            logger.warning("GET /api/recurring-transactions failed: %s (%s)", exc.code, exc.message)
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.get("/api/recurring-transactions/<schedule_id>")
@require_auth
def get_schedule(schedule_id: str):
    try:
        item = get_recurring_transaction_by_id(g.current_user, schedule_id)
        return success_response(data=item)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.post("/api/recurring-transactions")
@require_auth
@limiter.limit("40 per minute")
def create_schedule():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)
    try:
        schema = RecurringTransactionCreateSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)
    try:
        created = create_recurring_transaction(g.current_user, schema)
        return success_response(data=created, status_code=201)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.patch("/api/recurring-transactions/<schedule_id>")
@require_auth
@limiter.limit("60 per minute")
def patch_schedule(schedule_id: str):
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)
    try:
        schema = RecurringTransactionUpdateSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)
    try:
        updated = update_recurring_transaction(g.current_user, schedule_id, schema)
        return success_response(data=updated)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.delete("/api/recurring-transactions/<schedule_id>")
@require_auth
@limiter.limit("40 per minute")
def remove_schedule(schedule_id: str):
    try:
        data = delete_recurring_transaction(g.current_user, schedule_id)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.post("/api/recurring-transactions/<schedule_id>/pause")
@require_auth
def pause_schedule(schedule_id: str):
    try:
        data = pause_recurring_transaction(g.current_user, schedule_id)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.post("/api/recurring-transactions/<schedule_id>/resume")
@require_auth
def resume_schedule(schedule_id: str):
    try:
        data = resume_recurring_transaction(g.current_user, schedule_id)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.post("/api/recurring-transactions/<schedule_id>/cancel")
@require_auth
def cancel_schedule(schedule_id: str):
    try:
        data = cancel_recurring_transaction(g.current_user, schedule_id)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.get("/api/recurring-transactions/<schedule_id>/occurrences")
@require_auth
def get_occurrences(schedule_id: str):
    try:
        items, meta = list_recurring_occurrences(g.current_user, schedule_id, request.args.to_dict())
        return success_response(data=items, meta=meta)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.post("/api/recurring-transactions/<schedule_id>/confirm")
@require_auth
@limiter.limit("60 per minute")
def confirm_occurrence(schedule_id: str):
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a JSON object.", status_code=400)
    try:
        schema = OccurrenceConfirmSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)
    try:
        data = confirm_recurring_occurrence(g.current_user, schedule_id, schema)
        return success_response(data=data, status_code=201)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.post("/api/recurring-transactions/<schedule_id>/skip")
@require_auth
def skip_occurrence(schedule_id: str):
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a JSON object.", status_code=400)
    try:
        schema = OccurrenceSkipSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)
    try:
        data = skip_recurring_occurrence(g.current_user, schedule_id, schema)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@recurring_bp.post("/api/recurring-transactions/<schedule_id>/postpone")
@require_auth
def postpone_occurrence(schedule_id: str):
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)
    try:
        schema = OccurrencePostponeSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)
    try:
        data = postpone_recurring_occurrence(g.current_user, schedule_id, schema)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)
