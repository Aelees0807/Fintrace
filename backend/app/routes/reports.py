import logging
from flask import Blueprint, Response, g, request
from pydantic import ValidationError
from app.extensions import limiter
from app.middleware.authentication import require_auth
from app.schemas.report import (
    ReportGenerateSchema,
    ReportScheduleCreateSchema,
    ReportScheduleUpdateSchema,
)
from app.services.report_service import (
    create_report_schedule,
    delete_report_schedule,
    download_generated_report,
    generate_report,
    get_generated_report_by_id,
    list_generated_reports,
    list_report_history,
    list_report_schedules,
    send_test_scheduled_report,
    update_report_schedule,
)
from app.utils.responses import error_response, success_response
from app.utils.supabase_rest import SupabaseRestError

logger = logging.getLogger("fintrace.reports.routes")
reports_bp = Blueprint("reports", __name__)


def _validation_error_response(exc: ValidationError):
    details = {}
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", [])) or "body"
        details.setdefault(loc, []).append(err.get("msg", "Invalid value."))
    return error_response(
        code="VALIDATION_ERROR",
        message="Invalid report request payload.",
        status_code=400,
        details=details,
    )


@reports_bp.get("/api/reports")
@require_auth
def get_reports():
    try:
        items, meta = list_generated_reports(g.current_user, request.args.to_dict())
        return success_response(data=items, meta=meta)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@reports_bp.post("/api/reports/generate")
@require_auth
@limiter.limit("20 per minute")
def post_generate_report():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)
    try:
        schema = ReportGenerateSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)

    try:
        data = generate_report(g.current_user, schema)
        return success_response(data=data, status_code=201)
    except SupabaseRestError as exc:
        if exc.status_code >= 500:
            logger.warning("POST /api/reports/generate error: %s", exc.code)
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@reports_bp.get("/api/reports/preferences")
@require_auth
def get_preferences():
    try:
        items = list_report_schedules(g.current_user)
        return success_response(data=items)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@reports_bp.post("/api/reports/preferences")
@require_auth
@limiter.limit("20 per minute")
def post_preferences():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)
    try:
        schema = ReportScheduleCreateSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)

    try:
        created = create_report_schedule(g.current_user, schema)
        return success_response(data=created, status_code=201)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@reports_bp.patch("/api/reports/preferences/<schedule_id>")
@require_auth
@limiter.limit("30 per minute")
def patch_preferences(schedule_id: str):
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response(code="INVALID_JSON", message="Request body must be a valid JSON object.", status_code=400)
    try:
        schema = ReportScheduleUpdateSchema.model_validate(payload)
    except ValidationError as exc:
        return _validation_error_response(exc)

    try:
        updated = update_report_schedule(g.current_user, schedule_id, schema)
        return success_response(data=updated)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@reports_bp.delete("/api/reports/preferences/<schedule_id>")
@require_auth
@limiter.limit("30 per minute")
def remove_preferences(schedule_id: str):
    try:
        result = delete_report_schedule(g.current_user, schedule_id)
        return success_response(data=result)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@reports_bp.post("/api/reports/preferences/<schedule_id>/send-test")
@require_auth
@limiter.limit("5 per minute")
def post_send_test(schedule_id: str):
    try:
        data = send_test_scheduled_report(g.current_user, schedule_id)
        return success_response(data=data)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@reports_bp.get("/api/reports/history")
@require_auth
def get_history():
    try:
        items, meta = list_report_history(g.current_user, request.args.to_dict())
        return success_response(data=items, meta=meta)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@reports_bp.get("/api/reports/<report_id>")
@require_auth
def get_single_report(report_id: str):
    try:
        item = get_generated_report_by_id(g.current_user, report_id)
        return success_response(data=item)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@reports_bp.get("/api/reports/<report_id>/download")
@require_auth
def download_report(report_id: str):
    try:
        file_bytes, record = download_generated_report(g.current_user, report_id)
        return Response(
            file_bytes,
            status=200,
            mimetype=record["mime_type"],
            headers={
                "Content-Disposition": f'attachment; filename="{record["file_name"]}"',
                "Content-Length": str(len(file_bytes)),
            },
        )
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)
