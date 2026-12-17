from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import logging
import math
from pathlib import Path
from typing import Any
from flask import current_app
from app.schemas.report import (
    ReportGenerateSchema,
    ReportScheduleCreateSchema,
    ReportScheduleUpdateSchema,
)
from app.services.email_service import send_report_email
from app.services.report_data_service import build_report_dataset
from app.services.report_exporters import export_csv_bytes, export_excel_bytes, export_pdf_bytes
from app.services.report_scheduler import compute_next_scheduled_at, compute_reporting_period
from app.services.transaction_service import _validate_uuid_param
from app.utils.supabase_rest import (
    SupabaseRestError,
    rest_delete,
    rest_get,
    rest_patch,
    rest_post,
)

logger = logging.getLogger("fintrace.reports")

FORMAT_META = {
    "pdf": {"ext": "pdf", "mime": "application/pdf"},
    "excel": {"ext": "xlsx", "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
    "csv": {"ext": "csv", "mime": "text/csv; charset=utf-8"},
}


def _storage_root() -> Path | None:
    raw = (current_app.config.get("REPORT_STORAGE_DIR") or "").strip()
    if not raw:
        return None
    p = Path(raw)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _cleanup_expired_user_files(user_dir: Path, max_age_days: int = 30) -> None:
    if not user_dir.exists():
        return
    cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)
    for item in user_dir.iterdir():
        try:
            if item.is_file():
                mtime = datetime.fromtimestamp(item.stat().st_mtime, tz=timezone.utc)
                if mtime < cutoff:
                    item.unlink(missing_ok=True)
        except Exception:
            continue


def _write_private_report_file(user_id: str, report_id: str, ext: str, content: bytes) -> None:
    root = _storage_root()
    if root is None:
        return
    user_dir = (root / str(user_id)).resolve()
    if not user_dir.is_relative_to(root.resolve()):
        raise SupabaseRestError("VALIDATION_ERROR", "Invalid report storage path.", 400)
    user_dir.mkdir(parents=True, exist_ok=True)
    _cleanup_expired_user_files(user_dir)
    target = (user_dir / f"{report_id}.{ext}").resolve()
    if not target.is_relative_to(user_dir):
        raise SupabaseRestError("VALIDATION_ERROR", "Invalid report filename.", 400)
    target.write_bytes(content)


def _read_private_report_file(user_id: str, report_id: str, ext: str) -> bytes | None:
    root = _storage_root()
    if root is None:
        return None
    user_dir = (root / str(user_id)).resolve()
    target = (user_dir / f"{report_id}.{ext}").resolve()
    if target.is_relative_to(user_dir) and target.is_file():
        return target.read_bytes()
    return None


def _render_report_bytes(dataset: dict[str, Any], export_format: str) -> bytes:
    if export_format == "csv":
        return export_csv_bytes(dataset)
    if export_format == "excel":
        return export_excel_bytes(dataset)
    if export_format == "pdf":
        return export_pdf_bytes(dataset)
    raise SupabaseRestError("VALIDATION_ERROR", f"Unsupported export format: {export_format}", 400)


def generate_report(
    user_ctx: dict[str, Any],
    schema: ReportGenerateSchema,
    *,
    return_bytes: bool = False,
) -> dict[str, Any]:
    dataset = build_report_dataset(
        user_ctx,
        report_type=schema.report_type,
        period_preset=schema.period_preset,
        start_date=schema.start_date,
        end_date=schema.end_date,
        transaction_type=schema.transaction_type,
        category_id=schema.category_id,
        payment_method=schema.payment_method,
        transaction_channel=schema.transaction_channel,
        min_amount=schema.min_amount,
        max_amount=schema.max_amount,
    )

    file_bytes = _render_report_bytes(dataset, schema.export_format)
    max_bytes = int(current_app.config.get("MAX_REPORT_BYTES") or (15 * 1024 * 1024))
    if len(file_bytes) > max_bytes:
        raise SupabaseRestError(
            "REPORT_TOO_LARGE",
            "Generated report exceeds the maximum allowed size. Narrow your date range or filters.",
            400,
        )

    fmt_info = FORMAT_META[schema.export_format]
    file_name = (
        f"fintrace-{schema.report_type}-{dataset['period_start']}_to_{dataset['period_end']}.{fmt_info['ext']}"
    )

    created = rest_post(
        "generated_reports",
        user_ctx["access_token"],
        json_body={
            "user_id": user_ctx["id"],
            "report_type": schema.report_type,
            "export_format": schema.export_format,
            "period_preset": schema.period_preset,
            "period_start": dataset["period_start"],
            "period_end": dataset["period_end"],
            "filters_json": dataset["filters"],
            "file_name": file_name,
            "mime_type": fmt_info["mime"],
            "byte_size": len(file_bytes),
            "row_count": dataset["summary"]["row_count"],
            "summary_json": dataset["summary"],
            "status": "ready",
        },
    )[0]

    _write_private_report_file(user_ctx["id"], created["id"], fmt_info["ext"], file_bytes)

    if not return_bytes:
        from app.services.notification_service import dispatch_notification_safe

        dispatch_notification_safe(
            user_ctx,
            category="reports",
            priority="informational",
            event_type="report.generated",
            title=f"Your {dataset['report_title']} is ready",
            message=f"{schema.export_format.upper()} report covering {dataset['period_start']} to {dataset['period_end']} generated successfully.",
            related_entity_type="report",
            related_entity_id=created["id"],
            action_url="/reports",
        )

    result = {
        "report": created,
        "preview": {
            "report_title": dataset["report_title"],
            "period_start": dataset["period_start"],
            "period_end": dataset["period_end"],
            "summary": dataset["summary"],
            "expense_breakdown": dataset["expense_breakdown"],
            "income_breakdown": dataset["income_breakdown"],
            "payment_method_breakdown": dataset["payment_method_breakdown"],
            "channel_breakdown": dataset["channel_breakdown"],
            "budget_performance": dataset["budget_performance"],
            "recurring": dataset["recurring"],
            "transactions": dataset["transactions"][:100],
        },
    }
    if return_bytes:
        result["_bytes"] = file_bytes
        result["_dataset"] = dataset
    return result


def list_generated_reports(
    user_ctx: dict[str, Any],
    query: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    try:
        page = max(1, int(query.get("page", 1)))
        per_page = int(query.get("per_page", 20))
    except (TypeError, ValueError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", "Pagination parameters must be integers.", 400) from exc

    if per_page < 1 or per_page > 100:
        raise SupabaseRestError("VALIDATION_ERROR", "per_page must be between 1 and 100.", 400)

    params: list[tuple[str, str]] = [
        ("select", "*"),
        ("user_id", f"eq.{user_ctx['id']}"),
        ("order", "created_at.desc"),
    ]
    rtype = (query.get("report_type") or "").strip().lower()
    if rtype:
        params.append(("report_type", f"eq.{rtype}"))
    fmt = (query.get("export_format") or "").strip().lower()
    if fmt:
        params.append(("export_format", f"eq.{fmt}"))

    offset = (page - 1) * per_page
    rows, total = rest_get(
        "generated_reports",
        user_ctx["access_token"],
        params=params,
        range_header=f"{offset}-{offset + per_page - 1}",
        count_exact=True,
    )
    total_count = total if total is not None else len(rows)
    total_pages = max(1, math.ceil(total_count / per_page)) if total_count > 0 else 1
    return rows, {"page": page, "per_page": per_page, "total": total_count, "total_pages": total_pages}


def get_generated_report_by_id(user_ctx: dict[str, Any], report_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid_param(report_id, "report_id")
    rows, _ = rest_get(
        "generated_reports",
        user_ctx["access_token"],
        params=[
            ("id", f"eq.{valid_id}"),
            ("user_id", f"eq.{user_ctx['id']}"),
            ("select", "*"),
        ],
    )
    if not rows:
        raise SupabaseRestError("NOT_FOUND", "Report not found.", 404)
    return rows[0]


def download_generated_report(user_ctx: dict[str, Any], report_id: str) -> tuple[bytes, dict[str, Any]]:
    record = get_generated_report_by_id(user_ctx, report_id)
    fmt = record["export_format"]
    fmt_info = FORMAT_META.get(fmt)
    if not fmt_info:
        raise SupabaseRestError("VALIDATION_ERROR", "Unsupported report format.", 400)

    cached = _read_private_report_file(user_ctx["id"], record["id"], fmt_info["ext"])
    if cached is not None:
        return cached, record

    # Deterministically rebuild private stream if local cache was cleaned up or ephemeral instance restarted
    filters = record.get("filters_json") or {}
    dataset = build_report_dataset(
        user_ctx,
        report_type=record["report_type"],
        period_preset="custom",
        start_date=date.fromisoformat(str(record["period_start"])),
        end_date=date.fromisoformat(str(record["period_end"])),
        transaction_type=filters.get("transaction_type"),
        category_id=filters.get("category_id"),
        payment_method=filters.get("payment_method"),
        transaction_channel=filters.get("transaction_channel"),
        min_amount=Decimal(filters["min_amount"]) if filters.get("min_amount") is not None else None,
        max_amount=Decimal(filters["max_amount"]) if filters.get("max_amount") is not None else None,
    )
    rebuilt = _render_report_bytes(dataset, fmt)
    _write_private_report_file(user_ctx["id"], record["id"], fmt_info["ext"], rebuilt)
    return rebuilt, record


def _serialize_schedule_row(row: dict[str, Any]) -> dict[str, Any]:
    freq = row["frequency"]
    weekday = row.get("weekday") or (row.get("delivery_day") if freq == "weekly" else None)
    dom = row.get("day_of_month") or (row.get("delivery_day") if freq in ("monthly", "yearly") else None)
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "report_type": row.get("report_type") or "complete",
        "frequency": freq,
        "weekday": weekday,
        "day_of_month": dom,
        "month_of_year": row.get("month_of_year"),
        "delivery_time": str(row.get("delivery_time") or "09:00:00"),
        "timezone": row.get("timezone") or "Asia/Kolkata",
        "recipient_email": row["recipient_email"],
        "export_format": row.get("report_format") or "pdf",
        "is_enabled": bool(row.get("enabled", True)),
        "coverage_period": row.get("coverage_period") or "previous_period",
        "next_scheduled_at": row.get("next_run_at"),
        "last_sent_at": row.get("last_run_at"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def list_report_schedules(user_ctx: dict[str, Any]) -> list[dict[str, Any]]:
    rows, _ = rest_get(
        "report_preferences",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("select", "*"),
            ("order", "created_at.desc"),
        ],
    )
    return [_serialize_schedule_row(r) for r in rows]


def get_report_schedule_by_id(user_ctx: dict[str, Any], schedule_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid_param(schedule_id, "schedule_id")
    rows, _ = rest_get(
        "report_preferences",
        user_ctx["access_token"],
        params=[
            ("id", f"eq.{valid_id}"),
            ("user_id", f"eq.{user_ctx['id']}"),
            ("select", "*"),
        ],
    )
    if not rows:
        raise SupabaseRestError("NOT_FOUND", "Report schedule not found.", 404)
    return _serialize_schedule_row(rows[0])


def create_report_schedule(user_ctx: dict[str, Any], schema: ReportScheduleCreateSchema) -> dict[str, Any]:
    delivery_day = schema.weekday if schema.frequency == "weekly" else (schema.day_of_month or 1)
    next_run_utc = (
        compute_next_scheduled_at(
            frequency=schema.frequency,
            weekday=schema.weekday,
            day_of_month=schema.day_of_month,
            month_of_year=schema.month_of_year,
            delivery_time=schema.delivery_time,
            tz_name=schema.timezone,
        ).isoformat()
        if schema.is_enabled
        else None
    )

    created = rest_post(
        "report_preferences",
        user_ctx["access_token"],
        json_body={
            "user_id": user_ctx["id"],
            "enabled": schema.is_enabled,
            "report_type": schema.report_type,
            "frequency": schema.frequency,
            "delivery_day": delivery_day,
            "weekday": schema.weekday,
            "day_of_month": schema.day_of_month,
            "month_of_year": schema.month_of_year,
            "delivery_time": schema.delivery_time,
            "timezone": schema.timezone,
            "recipient_email": schema.recipient_email,
            "report_format": schema.export_format,
            "coverage_period": schema.coverage_period,
            "next_run_at": next_run_utc,
        },
    )[0]
    return _serialize_schedule_row(created)


def update_report_schedule(
    user_ctx: dict[str, Any],
    schedule_id: str,
    schema: ReportScheduleUpdateSchema,
) -> dict[str, Any]:
    existing = get_report_schedule_by_id(user_ctx, schedule_id)
    updates = schema.model_dump(exclude_unset=True)
    if not updates:
        raise SupabaseRestError("EMPTY_UPDATE", "Provide at least one field to update.", 400)

    next_freq = updates.get("frequency", existing["frequency"])
    next_wd = updates.get("weekday", existing["weekday"])
    next_dom = updates.get("day_of_month", existing["day_of_month"])
    next_moy = updates.get("month_of_year", existing["month_of_year"])
    next_time = updates.get("delivery_time", existing["delivery_time"])
    next_tz = updates.get("timezone", existing["timezone"])
    next_enabled = updates.get("is_enabled", existing["is_enabled"])

    if next_freq == "weekly":
        next_wd = next_wd or 1
        next_dom = None
        next_moy = None
        delivery_day = next_wd
    elif next_freq == "monthly":
        next_wd = None
        next_dom = next_dom or 1
        next_moy = None
        delivery_day = next_dom
    else:
        next_wd = None
        next_dom = next_dom or 1
        next_moy = next_moy or 1
        delivery_day = next_dom

    db_payload: dict[str, Any] = {
        "frequency": next_freq,
        "delivery_day": delivery_day,
        "weekday": next_wd,
        "day_of_month": next_dom,
        "month_of_year": next_moy,
        "delivery_time": next_time,
        "timezone": next_tz,
        "enabled": bool(next_enabled),
    }
    if "report_type" in updates:
        db_payload["report_type"] = updates["report_type"]
    if "recipient_email" in updates:
        db_payload["recipient_email"] = updates["recipient_email"]
    if "export_format" in updates:
        db_payload["report_format"] = updates["export_format"]
    if "coverage_period" in updates:
        db_payload["coverage_period"] = updates["coverage_period"]

    db_payload["next_run_at"] = (
        compute_next_scheduled_at(
            frequency=next_freq,
            weekday=next_wd,
            day_of_month=next_dom,
            month_of_year=next_moy,
            delivery_time=next_time,
            tz_name=next_tz,
        ).isoformat()
        if next_enabled
        else None
    )

    patched = rest_patch(
        "report_preferences",
        user_ctx["access_token"],
        params={"id": f"eq.{existing['id']}", "user_id": f"eq.{user_ctx['id']}"},
        json_body=db_payload,
    )
    if not patched:
        raise SupabaseRestError("NOT_FOUND", "Report schedule not found.", 404)
    return _serialize_schedule_row(patched[0])


def delete_report_schedule(user_ctx: dict[str, Any], schedule_id: str) -> dict[str, Any]:
    valid_id = _validate_uuid_param(schedule_id, "schedule_id")
    deleted = rest_delete(
        "report_preferences",
        user_ctx["access_token"],
        params={"id": f"eq.{valid_id}", "user_id": f"eq.{user_ctx['id']}"},
    )
    if not deleted:
        raise SupabaseRestError("NOT_FOUND", "Report schedule not found.", 404)
    return {"deleted_id": valid_id}


def list_report_history(
    user_ctx: dict[str, Any],
    query: dict[str, str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    try:
        page = max(1, int(query.get("page", 1)))
        per_page = int(query.get("per_page", 20))
    except (TypeError, ValueError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", "Pagination parameters must be integers.", 400) from exc

    if per_page < 1 or per_page > 100:
        raise SupabaseRestError("VALIDATION_ERROR", "per_page must be between 1 and 100.", 400)

    offset = (page - 1) * per_page
    rows, total = rest_get(
        "report_logs",
        user_ctx["access_token"],
        params=[
            ("select", "*"),
            ("user_id", f"eq.{user_ctx['id']}"),
            ("order", "created_at.desc"),
        ],
        range_header=f"{offset}-{offset + per_page - 1}",
        count_exact=True,
    )
    total_count = total if total is not None else len(rows)
    total_pages = max(1, math.ceil(total_count / per_page)) if total_count > 0 else 1
    return rows, {"page": page, "per_page": per_page, "total": total_count, "total_pages": total_pages}


def send_test_scheduled_report(user_ctx: dict[str, Any], schedule_id: str) -> dict[str, Any]:
    schedule = get_report_schedule_by_id(user_ctx, schedule_id)
    now_utc = datetime.now(timezone.utc)
    p_start, p_end = compute_reporting_period(
        frequency=schedule["frequency"],
        coverage_period=schedule["coverage_period"],
        scheduled_utc=now_utc,
        tz_name=schedule["timezone"],
    )

    gen_schema = ReportGenerateSchema(
        report_type=schedule["report_type"],
        export_format=schedule["export_format"],
        period_preset="custom",
        start_date=p_start,
        end_date=p_end,
    )
    generated = generate_report(user_ctx, gen_schema, return_bytes=True)
    report_rec = generated["report"]
    dataset = generated["_dataset"]
    file_bytes = generated["_bytes"]

    delivery = send_report_email(
        recipient_email=schedule["recipient_email"],
        recipient_name=dataset["user"]["name"],
        report_title=dataset["report_title"],
        period_start=dataset["period_start"],
        period_end=dataset["period_end"],
        summary=dataset["summary"],
        currency=dataset["user"]["currency"],
        report_id=report_rec["id"],
        file_name=report_rec["file_name"],
        file_bytes=file_bytes,
        mime_type=report_rec["mime_type"],
    )
    return {
        "sent": True,
        "recipient_email": schedule["recipient_email"],
        "message_id": delivery["message_id"],
        "attached": delivery["attached"],
        "report_id": report_rec["id"],
    }
