from datetime import datetime, timezone
import json
import logging
from flask import Blueprint, Response, current_app, g, request
from pydantic import ValidationError
from app.extensions import limiter
from app.middleware.authentication import require_auth
from app.schemas.data_management import BackupRestoreConfirmSchema, BackupRestorePreviewSchema
from app.services.data_management_service import (
    execute_backup_restore,
    export_personal_data,
    generate_json_backup,
    validate_and_preview_backup,
)
from app.utils.responses import error_response, success_response
from app.utils.supabase_rest import SupabaseRestError

logger = logging.getLogger("fintrace.data_management.routes")
data_management_bp = Blueprint("data_management", __name__)


def _parse_uploaded_or_json_backup():
    """Parse multipart .json upload or JSON body safely with size and extension checks."""
    max_bytes = int(current_app.config.get("MAX_BACKUP_BYTES") or (5 * 1024 * 1024))

    if "file" in request.files:
        uploaded = request.files["file"]
        filename = (uploaded.filename or "").strip()
        if not filename.lower().endswith(".json"):
            return None, None, error_response(
                code="INVALID_FILE_EXTENSION",
                message="Only .json Fintrace backup files are supported.",
                status_code=400,
            )
        raw_bytes = uploaded.read(max_bytes + 1)
        if len(raw_bytes) > max_bytes:
            return None, None, error_response(
                code="BACKUP_TOO_LARGE",
                message="Uploaded backup file exceeds the 5 MB size limit.",
                status_code=413,
            )
        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, None, error_response(
                code="INVALID_JSON",
                message="Uploaded file does not contain valid UTF-8 JSON.",
                status_code=400,
            )
        conflict_mode = (request.form.get("conflict_mode") or "skip").strip()
        confirm_val = (request.form.get("confirm") or "").strip().lower() in ("true", "1", "yes")
        return {"backup": parsed, "conflict_mode": conflict_mode, "confirm": confirm_val}, parsed, None

    if request.content_length and request.content_length > max_bytes + 4096:
        return None, None, error_response(
            code="BACKUP_TOO_LARGE",
            message="Backup payload exceeds the 5 MB size limit.",
            status_code=413,
        )

    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return None, None, error_response(
            code="INVALID_JSON",
            message="Request body must be valid JSON.",
            status_code=400,
        )
    return payload, payload.get("backup"), None


@data_management_bp.get("/api/data-management/export")
@require_auth
@limiter.limit("15 per minute")
def get_personal_export():
    fmt = (request.args.get("format") or "json").strip().lower()
    try:
        file_bytes, file_name, mime_type = export_personal_data(g.current_user, fmt)
        return Response(
            file_bytes,
            status=200,
            mimetype=mime_type,
            headers={
                "Content-Disposition": f'attachment; filename="{file_name}"',
                "Content-Length": str(len(file_bytes)),
            },
        )
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@data_management_bp.get("/api/data-management/backup")
@require_auth
@limiter.limit("15 per minute")
def get_backup_download():
    try:
        backup_doc = generate_json_backup(g.current_user)
        raw_bytes = json.dumps(backup_doc, indent=2).encode("utf-8")
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        file_name = f"fintrace-backup-{today_str}.json"
        return Response(
            raw_bytes,
            status=200,
            mimetype="application/json; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{file_name}"',
                "Content-Length": str(len(raw_bytes)),
            },
        )
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@data_management_bp.post("/api/data-management/restore/preview")
@require_auth
@limiter.limit("20 per minute")
def post_restore_preview():
    payload, _, err_resp = _parse_uploaded_or_json_backup()
    if err_resp is not None:
        return err_resp

    try:
        validated = BackupRestorePreviewSchema.model_validate(
            {
                "backup": payload.get("backup"),
                "conflict_mode": payload.get("conflict_mode", "skip"),
            }
        )
    except ValidationError as exc:
        details = {
            ".".join(str(x) for x in err.get("loc", [])) or "body": [err.get("msg", "Invalid value.")]
            for err in exc.errors()
        }
        return error_response(
            code="VALIDATION_ERROR",
            message="Invalid backup preview payload.",
            status_code=400,
            details=details,
        )

    try:
        preview = validate_and_preview_backup(
            g.current_user,
            validated.backup,
            conflict_mode=validated.conflict_mode,
        )
        preview.pop("_normalized", None)
        return success_response(data=preview)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)


@data_management_bp.post("/api/data-management/restore")
@require_auth
@limiter.limit("10 per minute")
def post_restore_commit():
    payload, _, err_resp = _parse_uploaded_or_json_backup()
    if err_resp is not None:
        return err_resp

    try:
        validated = BackupRestoreConfirmSchema.model_validate(
            {
                "backup": payload.get("backup"),
                "conflict_mode": payload.get("conflict_mode", "skip"),
                "confirm": payload.get("confirm", False),
            }
        )
    except ValidationError as exc:
        details = {
            ".".join(str(x) for x in err.get("loc", [])) or "body": [err.get("msg", "Invalid value.")]
            for err in exc.errors()
        }
        return error_response(
            code="VALIDATION_ERROR",
            message="Invalid backup restore payload.",
            status_code=400,
            details=details,
        )

    try:
        outcome = execute_backup_restore(
            g.current_user,
            validated.backup,
            conflict_mode=validated.conflict_mode,
            confirm=validated.confirm,
        )
        return success_response(data=outcome)
    except SupabaseRestError as exc:
        return error_response(code=exc.code, message=exc.message, status_code=exc.status_code, details=exc.details)
