import csv
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import io
import json
import logging
from typing import Any
import uuid
from flask import current_app
import openpyxl
from openpyxl.styles import Font, PatternFill
from app.services.report_data_service import build_report_dataset
from app.services.report_exporters import (
    export_pdf_bytes,
    sanitize_spreadsheet_cell,
)
from app.utils.constants import (
    CATEGORY_TYPES,
    MAX_FINANCIAL_AMOUNT,
    TRANSACTION_TYPES,
    resolve_and_validate_channel,
)
from app.utils.supabase_rest import (
    SupabaseRestError,
    get_service_role_token,
    rest_get,
    rest_rpc,
)

logger = logging.getLogger("fintrace.data_management")

BACKUP_VERSION = "1.0"
SCHEMA_VERSION = "2026.12.phase9"
FORBIDDEN_BACKUP_KEYS = {
    "password",
    "password_hash",
    "access_token",
    "refresh_token",
    "otp",
    "otp_hash",
    "authorization_token_hash",
    "api_key",
    "resend_api_key",
    "service_role_key",
}
VALID_BUDGET_PERIODS = {"weekly", "monthly", "quarterly", "yearly", "custom"}
VALID_RECURRING_FREQS = {"daily", "weekly", "biweekly", "monthly", "quarterly", "half_yearly", "yearly", "custom"}
VALID_RECURRING_STATUSES = {"active", "paused", "cancelled", "completed"}
VALID_REPORT_FREQS = {"weekly", "monthly", "yearly"}
VALID_REPORT_FORMATS = {"pdf", "csv", "excel"}
VALID_REPORT_TYPES = {"complete", "expense", "income", "budget", "recurring"}


def _fetch_all_paged(
    table: str,
    access_token: str,
    *,
    params: list[tuple[str, str]],
    chunk_size: int = 500,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    offset = 0
    while True:
        rows, _ = rest_get(
            table,
            access_token,
            params=params,
            range_header=f"{offset}-{offset + chunk_size - 1}",
        )
        if not rows:
            break
        results.extend(rows)
        if len(rows) < chunk_size:
            break
        offset += chunk_size
    return results


def _collect_user_records(user_ctx: dict[str, Any]) -> dict[str, Any]:
    token = user_ctx["access_token"]
    user_id = user_ctx["id"]

    profile_rows, _ = rest_get(
        "profiles",
        token,
        params=[
            ("id", f"eq.{user_id}"),
            ("select", "full_name,email,currency,date_format,timezone"),
            ("limit", "1"),
        ],
    )
    profile = profile_rows[0] if profile_rows else {}

    categories = _fetch_all_paged(
        "categories",
        token,
        params=[
            ("select", "id,name,icon,color,type,is_default"),
            ("or", f"(is_default.eq.true,user_id.eq.{user_id})"),
            ("order", "is_default.desc,name.asc"),
        ],
    )
    budgets = _fetch_all_paged(
        "budgets",
        token,
        params=[
            ("select", "id,category_id,amount,period,start_date,end_date,created_at"),
            ("user_id", f"eq.{user_id}"),
            ("order", "start_date.desc"),
        ],
    )
    recurring = _fetch_all_paged(
        "recurring_transactions",
        token,
        params=[
            (
                "select",
                "id,title,description,notes,amount,transaction_type,category_id,payment_method,"
                "transaction_channel,recurrence_frequency,recurrence_interval,recurrence_unit,"
                "start_date,end_date,next_due_date,last_generated_date,generation_mode,"
                "reminder_days_before,status,timezone",
            ),
            ("user_id", f"eq.{user_id}"),
            ("order", "created_at.desc"),
        ],
    )
    transactions = _fetch_all_paged(
        "transactions",
        token,
        params=[
            (
                "select",
                "id,category_id,recurring_transaction_id,title,description,amount,"
                "transaction_type,transaction_date,payment_method,transaction_channel,notes,created_at",
            ),
            ("user_id", f"eq.{user_id}"),
            ("order", "transaction_date.desc,created_at.desc"),
        ],
    )
    report_preferences = _fetch_all_paged(
        "report_preferences",
        token,
        params=[
            (
                "select",
                "id,enabled,frequency,report_type,delivery_day,weekday,day_of_month,"
                "month_of_year,delivery_time,timezone,recipient_email,report_format,coverage_period",
            ),
            ("user_id", f"eq.{user_id}"),
            ("order", "created_at.asc"),
        ],
    )

    clean_txns = []
    for t in transactions:
        amt = Decimal(str(t["amount"])).quantize(Decimal("0.01"))
        clean_txns.append(
            {
                "id": t["id"],
                "category_id": t["category_id"],
                "recurring_transaction_id": t.get("recurring_transaction_id"),
                "title": t["title"],
                "description": t.get("description"),
                "amount": str(amt),
                "transaction_type": t["transaction_type"],
                "transaction_date": t["transaction_date"],
                "payment_method": t["payment_method"],
                "transaction_channel": t["transaction_channel"],
                "notes": t.get("notes"),
            }
        )

    clean_budgets = []
    for b in budgets:
        amt = Decimal(str(b["amount"])).quantize(Decimal("0.01"))
        clean_budgets.append(
            {
                "id": b["id"],
                "category_id": b.get("category_id"),
                "amount": str(amt),
                "period": b["period"],
                "start_date": b["start_date"],
                "end_date": b["end_date"],
            }
        )

    clean_recurring = []
    for r in recurring:
        amt = Decimal(str(r["amount"])).quantize(Decimal("0.01"))
        clean_recurring.append(
            {
                "id": r["id"],
                "title": r["title"],
                "description": r.get("description"),
                "notes": r.get("notes"),
                "amount": str(amt),
                "transaction_type": r["transaction_type"],
                "category_id": r["category_id"],
                "payment_method": r["payment_method"],
                "transaction_channel": r["transaction_channel"],
                "recurrence_frequency": r["recurrence_frequency"],
                "recurrence_interval": r.get("recurrence_interval") or 1,
                "recurrence_unit": r.get("recurrence_unit") or "months",
                "start_date": r["start_date"],
                "end_date": r.get("end_date"),
                "next_due_date": r.get("next_due_date"),
                "last_generated_date": r.get("last_generated_date"),
                "generation_mode": r.get("generation_mode") or "auto",
                "reminder_days_before": r.get("reminder_days_before"),
                "status": r.get("status") or "active",
                "timezone": r.get("timezone") or "Asia/Kolkata",
            }
        )

    return {
        "profile": {
            "full_name": profile.get("full_name") or user_ctx.get("full_name") or "",
            "email": profile.get("email") or user_ctx.get("email") or "",
            "currency": profile.get("currency") or "INR",
            "date_format": profile.get("date_format") or "DD MMM YYYY",
            "timezone": profile.get("timezone") or "Asia/Kolkata",
        },
        "categories": categories,
        "budgets": clean_budgets,
        "recurring_transactions": clean_recurring,
        "transactions": clean_txns,
        "report_preferences": report_preferences,
    }


def generate_json_backup(user_ctx: dict[str, Any], *, emit_notification: bool = True) -> dict[str, Any]:
    """Generate a complete, secret-free JSON backup of the authenticated user's records."""
    records = _collect_user_records(user_ctx)
    txns = records["transactions"]
    income_count = sum(1 for t in txns if t["transaction_type"] == "income")
    expense_count = sum(1 for t in txns if t["transaction_type"] == "expense")
    custom_cat_count = sum(1 for c in records["categories"] if not c.get("is_default"))

    backup_payload = {
        "backup_version": BACKUP_VERSION,
        "schema_version": SCHEMA_VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "preferences": {
            "currency": records["profile"]["currency"],
            "date_format": records["profile"]["date_format"],
            "timezone": records["profile"]["timezone"],
        },
        "counts": {
            "categories": len(records["categories"]),
            "custom_categories": custom_cat_count,
            "budgets": len(records["budgets"]),
            "recurring_transactions": len(records["recurring_transactions"]),
            "transactions": len(txns),
            "income_transactions": income_count,
            "expense_transactions": expense_count,
            "report_preferences": len(records["report_preferences"]),
        },
        "data": {
            "categories": records["categories"],
            "budgets": records["budgets"],
            "recurring_transactions": records["recurring_transactions"],
            "transactions": txns,
            "report_preferences": records["report_preferences"],
        },
    }
    if emit_notification:
        from app.services.notification_service import dispatch_notification_safe

        dispatch_notification_safe(
            user_ctx,
            category="security",
            priority="informational",
            event_type="security.backup_generated",
            title="Financial JSON Backup Created",
            message=f"Generated portable backup containing {len(txns)} transaction(s), {len(records['budgets'])} budget(s), and {len(records['recurring_transactions'])} recurring schedule(s).",
            related_entity_type="backup",
            action_url="/settings?tab=data",
        )
    return backup_payload


def export_personal_data(user_ctx: dict[str, Any], export_format: str) -> tuple[bytes, str, str]:
    """Export all personal Fintrace financial data in JSON, CSV, Excel, or PDF format."""
    fmt = (export_format or "json").strip().lower()
    if fmt not in ("json", "csv", "excel", "pdf"):
        raise SupabaseRestError("VALIDATION_ERROR", "Unsupported export format. Choose json, csv, excel, or pdf.", 400)

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if fmt == "json":
        payload = generate_json_backup(user_ctx, emit_notification=False)
        raw = json.dumps(payload, indent=2).encode("utf-8")
        return raw, f"fintrace-personal-data-{today_str}.json", "application/json; charset=utf-8"

    records = _collect_user_records(user_ctx)
    cat_lookup = {c["id"]: c["name"] for c in records["categories"]}

    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Record Type",
                "Date",
                "Title",
                "Transaction Type",
                "Category",
                "Amount",
                "Payment Method",
                "Channel",
                "Description",
                "Notes",
            ]
        )
        for txn in records["transactions"]:
            writer.writerow(
                [
                    "Transaction",
                    txn["transaction_date"],
                    sanitize_spreadsheet_cell(txn["title"]),
                    txn["transaction_type"],
                    sanitize_spreadsheet_cell(cat_lookup.get(txn["category_id"], "Unknown")),
                    txn["amount"],
                    txn["payment_method"],
                    txn["transaction_channel"],
                    sanitize_spreadsheet_cell(txn.get("description") or ""),
                    sanitize_spreadsheet_cell(txn.get("notes") or ""),
                ]
            )
        return (
            buf.getvalue().encode("utf-8-sig"),
            f"fintrace-personal-ledger-{today_str}.csv",
            "text/csv; charset=utf-8",
        )

    if fmt == "excel":
        wb = openpyxl.Workbook()
        header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
        header_font = Font(color="FFFFFF", bold=True)

        def _write_sheet(ws, headers: list[str], rows_data: list[list[Any]]) -> None:
            ws.append(headers)
            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
            for r in rows_data:
                ws.append([sanitize_spreadsheet_cell(v) if isinstance(v, str) else v for v in r])

        ws_ov = wb.active
        ws_ov.title = "Overview"
        _write_sheet(
            ws_ov,
            ["Metric", "Value"],
            [
                ["Account Name", records["profile"]["full_name"]],
                ["Currency", records["profile"]["currency"]],
                ["Timezone", records["profile"]["timezone"]],
                ["Exported At (UTC)", datetime.now(timezone.utc).isoformat()],
                ["Total Transactions", len(records["transactions"])],
                ["Budgets", len(records["budgets"])],
                ["Recurring Schedules", len(records["recurring_transactions"])],
                ["Report Schedules", len(records["report_preferences"])],
            ],
        )

        ws_txn = wb.create_sheet("Transactions")
        _write_sheet(
            ws_txn,
            ["Date", "Title", "Type", "Category", "Amount", "Payment Method", "Channel", "Description", "Notes"],
            [
                [
                    t["transaction_date"],
                    t["title"],
                    t["transaction_type"],
                    cat_lookup.get(t["category_id"], ""),
                    float(Decimal(t["amount"])),
                    t["payment_method"],
                    t["transaction_channel"],
                    t.get("description") or "",
                    t.get("notes") or "",
                ]
                for t in records["transactions"]
            ],
        )

        ws_cat = wb.create_sheet("Categories")
        _write_sheet(
            ws_cat,
            ["Name", "Type", "Default"],
            [[c["name"], c["type"], "Yes" if c.get("is_default") else "No"] for c in records["categories"]],
        )

        ws_bud = wb.create_sheet("Budgets")
        _write_sheet(
            ws_bud,
            ["Scope", "Period", "Start Date", "End Date", "Limit Amount"],
            [
                [
                    cat_lookup.get(b["category_id"], "Overall") if b.get("category_id") else "Overall",
                    b["period"],
                    b["start_date"],
                    b["end_date"],
                    float(Decimal(b["amount"])),
                ]
                for b in records["budgets"]
            ],
        )

        ws_rec = wb.create_sheet("Recurring Schedules")
        _write_sheet(
            ws_rec,
            ["Title", "Type", "Category", "Amount", "Frequency", "Status", "Start Date", "Next Due Date"],
            [
                [
                    r["title"],
                    r["transaction_type"],
                    cat_lookup.get(r["category_id"], ""),
                    float(Decimal(r["amount"])),
                    r["recurrence_frequency"],
                    r["status"],
                    r["start_date"],
                    r.get("next_due_date") or "",
                ]
                for r in records["recurring_transactions"]
            ],
        )

        ws_rep = wb.create_sheet("Report Preferences")
        _write_sheet(
            ws_rep,
            ["Enabled", "Report Type", "Frequency", "Recipient Email", "Format", "Timezone"],
            [
                [
                    "Yes" if rp.get("enabled") else "No",
                    rp.get("report_type") or "complete",
                    rp.get("frequency") or "monthly",
                    rp.get("recipient_email") or "",
                    rp.get("report_format") or "pdf",
                    rp.get("timezone") or "Asia/Kolkata",
                ]
                for rp in records["report_preferences"]
            ],
        )

        out = io.BytesIO()
        wb.save(out)
        return (
            out.getvalue(),
            f"fintrace-personal-data-{today_str}.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    # PDF export reuses Phase 8 report dataset & ReportLab builder cleanly
    all_dates = [t["transaction_date"] for t in records["transactions"] if t.get("transaction_date")]
    start_d = date.fromisoformat(min(all_dates)) if all_dates else date.today().replace(day=1)
    end_d = date.fromisoformat(max(all_dates)) if all_dates else date.today()
    if end_d < start_d:
        end_d = start_d
    dataset = build_report_dataset(
        user_ctx,
        report_type="complete",
        period_preset="custom",
        start_date=start_d,
        end_date=end_d,
    )
    pdf_bytes = export_pdf_bytes(dataset)
    return (
        pdf_bytes,
        f"fintrace-personal-statement-{today_str}.pdf",
        "application/pdf",
    )


def _contains_forbidden_key(obj: Any) -> str | None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).strip().lower() in FORBIDDEN_BACKUP_KEYS:
                return str(k)
            found = _contains_forbidden_key(v)
            if found:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = _contains_forbidden_key(item)
            if found:
                return found
    return None


def _parse_positive_amount(raw_val: Any) -> Decimal | None:
    try:
        dec = Decimal(str(raw_val))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not dec.is_finite() or dec <= Decimal("0") or dec > MAX_FINANCIAL_AMOUNT:
        return None
    return dec.quantize(Decimal("0.01"))


def _parse_iso_date_str(raw_val: Any) -> str | None:
    if not raw_val:
        return None
    try:
        return date.fromisoformat(str(raw_val).strip()).isoformat()
    except (TypeError, ValueError):
        return None


def _is_valid_uuid(raw_val: Any) -> bool:
    if not raw_val:
        return False
    try:
        uuid.UUID(str(raw_val).strip())
        return True
    except (TypeError, ValueError):
        return False


def validate_and_preview_backup(
    user_ctx: dict[str, Any],
    raw_backup: dict[str, Any],
    *,
    conflict_mode: str = "skip",
) -> dict[str, Any]:
    """
    Strictly validate uploaded Fintrace JSON backup structure, schema compatibility,
    monetary precision, payment method/channel invariants, category references, and
    duplicate conflicts against the user's existing records.
    """
    if conflict_mode not in ("skip", "error"):
        raise SupabaseRestError("VALIDATION_ERROR", "conflict_mode must be 'skip' or 'error'.", 400)

    if not isinstance(raw_backup, dict):
        raise SupabaseRestError("INVALID_BACKUP", "Backup payload must be a JSON object.", 400)

    serialized_size = len(json.dumps(raw_backup).encode("utf-8"))
    max_bytes = int(current_app.config.get("MAX_BACKUP_BYTES") or (5 * 1024 * 1024))
    if serialized_size > max_bytes:
        raise SupabaseRestError("BACKUP_TOO_LARGE", "Backup exceeds maximum 5 MB upload size.", 413)

    bad_key = _contains_forbidden_key(raw_backup)
    if bad_key:
        raise SupabaseRestError(
            "UNSUPPORTED_BACKUP_FIELDS",
            f"Backup contains disallowed sensitive credential field '{bad_key}'.",
            400,
        )

    errors: list[str] = []
    if str(raw_backup.get("backup_version") or "") != BACKUP_VERSION:
        errors.append(f"Unsupported backup_version '{raw_backup.get('backup_version')}'. Expected '{BACKUP_VERSION}'.")

    schema_ver = str(raw_backup.get("schema_version") or "")
    if not schema_ver.startswith("2026."):
        errors.append(f"Incompatible schema_version '{schema_ver}'.")

    exported_at = raw_backup.get("exported_at")
    if not exported_at or not isinstance(exported_at, str):
        errors.append("Missing backup exported_at timestamp.")

    data = raw_backup.get("data")
    if not isinstance(data, dict):
        errors.append("Backup 'data' section must be a JSON object.")

    if errors:
        raise SupabaseRestError("INVALID_BACKUP", errors[0], 400, details={"errors": errors})

    in_cats = data.get("categories") or []
    in_budgets = data.get("budgets") or []
    in_rec = data.get("recurring_transactions") or []
    in_txns = data.get("transactions") or []
    in_prefs = data.get("report_preferences") or []

    for label, section in (
        ("categories", in_cats),
        ("budgets", in_budgets),
        ("recurring_transactions", in_rec),
        ("transactions", in_txns),
        ("report_preferences", in_prefs),
    ):
        if not isinstance(section, list):
            raise SupabaseRestError("INVALID_BACKUP", f"Backup 'data.{label}' must be a list.", 400)

    existing = _collect_user_records(user_ctx)
    existing_cat_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    existing_cat_by_id: dict[str, dict[str, Any]] = {}
    for c in existing["categories"]:
        existing_cat_by_id[str(c["id"])] = c
        existing_cat_by_key[(c["name"].strip().lower(), c["type"])] = c

    # 1. Validate Categories & build resolution map
    backup_cat_map: dict[str, dict[str, Any]] = {}
    cat_new_count = 0
    cat_skip_count = 0
    seen_custom_keys: set[tuple[str, str]] = set()
    clean_cats: list[dict[str, Any]] = []

    for idx, cat in enumerate(in_cats):
        if not isinstance(cat, dict):
            errors.append(f"categories[{idx}]: must be an object.")
            continue
        name = str(cat.get("name") or "").strip()
        ctype = str(cat.get("type") or "").strip()
        if not name or len(name) > 50:
            errors.append(f"categories[{idx}]: invalid category name.")
            continue
        if ctype not in CATEGORY_TYPES:
            errors.append(f"categories[{idx}]: invalid category type '{ctype}'.")
            continue

        key = (name.lower(), ctype)
        is_def = bool(cat.get("is_default"))
        orig_id = str(cat.get("id") or "")

        matched_existing = existing_cat_by_key.get(key)
        resolved_type = ctype
        if matched_existing:
            cat_skip_count += 1
            resolved_type = matched_existing["type"]
        elif is_def:
            errors.append(f"categories[{idx}]: default category '{name}' ({ctype}) does not exist in target database.")
            continue
        else:
            if key not in seen_custom_keys:
                seen_custom_keys.add(key)
                cat_new_count += 1
            else:
                cat_skip_count += 1

        if orig_id:
            backup_cat_map[orig_id] = {"name": name, "type": resolved_type}

        clean_cats.append(
            {
                "id": orig_id or str(uuid.uuid4()),
                "name": name,
                "icon": str(cat.get("icon") or "tag")[:50],
                "color": str(cat.get("color") or "#0F766E")[:20],
                "type": ctype,
                "is_default": is_def,
            }
        )

    def _resolve_cat_meta(cat_id: Any) -> dict[str, Any] | None:
        sid = str(cat_id or "").strip()
        if not sid:
            return None
        if sid in backup_cat_map:
            return backup_cat_map[sid]
        if sid in existing_cat_by_id:
            return {"name": existing_cat_by_id[sid]["name"], "type": existing_cat_by_id[sid]["type"]}
        return None

    def _resolved_db_cat_id(orig_cat_id: Any) -> str | None:
        sid = str(orig_cat_id or "").strip()
        if not sid:
            return None
        if sid in existing_cat_by_id:
            return sid
        meta = backup_cat_map.get(sid)
        if meta:
            match = existing_cat_by_key.get((meta["name"].strip().lower(), meta["type"]))
            if match:
                return str(match["id"])
        return None

    # 2. Validate Budgets
    bud_new_count = 0
    bud_skip_count = 0
    clean_budgets: list[dict[str, Any]] = []
    seen_bud_windows: list[tuple[str | None, str, str]] = [
        (b.get("category_id"), b["start_date"], b["end_date"]) for b in existing["budgets"]
    ]

    for idx, b in enumerate(in_budgets):
        if not isinstance(b, dict):
            errors.append(f"budgets[{idx}]: must be an object.")
            continue
        amt = _parse_positive_amount(b.get("amount"))
        period = str(b.get("period") or "").strip()
        sd = _parse_iso_date_str(b.get("start_date"))
        ed = _parse_iso_date_str(b.get("end_date"))
        raw_cid = b.get("category_id")

        if amt is None:
            errors.append(f"budgets[{idx}]: amount must be a valid positive number.")
        if period not in VALID_BUDGET_PERIODS:
            errors.append(f"budgets[{idx}]: invalid budget period '{period}'.")
        if not sd or not ed or ed < sd:
            errors.append(f"budgets[{idx}]: invalid start_date/end_date range.")
        if raw_cid:
            meta = _resolve_cat_meta(raw_cid)
            if not meta:
                errors.append(f"budgets[{idx}]: referenced category '{raw_cid}' is missing.")
            elif meta["type"] not in ("expense", "both"):
                errors.append(f"budgets[{idx}]: budget category must be expense-compatible.")

        if len(errors) >= 25:
            break

        resolved_cid = _resolved_db_cat_id(raw_cid) if raw_cid else None
        is_dup = False
        if sd and ed:
            for ecid, esd, eed in seen_bud_windows:
                if ((resolved_cid is None and ecid is None) or (resolved_cid is not None and resolved_cid == ecid)) and esd <= ed and eed >= sd:
                    is_dup = True
                    break
        if is_dup:
            bud_skip_count += 1
        else:
            bud_new_count += 1
            if sd and ed:
                seen_bud_windows.append((resolved_cid, sd, ed))

        clean_budgets.append(
            {
                "category_id": str(raw_cid) if raw_cid else None,
                "amount": str(amt or "0.00"),
                "period": period,
                "start_date": sd,
                "end_date": ed,
            }
        )

    # 3. Validate Recurring Schedules
    rec_new_count = 0
    rec_skip_count = 0
    clean_rec: list[dict[str, Any]] = []
    seen_rec_keys: set[tuple[str, str, str, str, str]] = {
        (
            r["title"].strip().lower(),
            str(Decimal(r["amount"]).quantize(Decimal("0.01"))),
            r["transaction_type"],
            r["recurrence_frequency"],
            r["start_date"],
        )
        for r in existing["recurring_transactions"]
    }
    valid_rec_ids = {str(r["id"]) for r in in_rec if isinstance(r, dict) and _is_valid_uuid(r.get("id"))}

    for idx, r in enumerate(in_rec):
        if len(errors) >= 25:
            break
        if not isinstance(r, dict):
            errors.append(f"recurring_transactions[{idx}]: must be an object.")
            continue
        title = str(r.get("title") or "").strip()
        amt = _parse_positive_amount(r.get("amount"))
        ttype = str(r.get("transaction_type") or "").strip()
        pm = str(r.get("payment_method") or "").strip()
        ch = r.get("transaction_channel")
        freq = str(r.get("recurrence_frequency") or "").strip()
        sd = _parse_iso_date_str(r.get("start_date"))
        ed = _parse_iso_date_str(r.get("end_date")) if r.get("end_date") else None
        status = str(r.get("status") or "active").strip()
        raw_cid = r.get("category_id")

        if not title or len(title) > 120:
            errors.append(f"recurring_transactions[{idx}]: invalid title.")
        if amt is None:
            errors.append(f"recurring_transactions[{idx}]: invalid amount.")
        if ttype not in TRANSACTION_TYPES:
            errors.append(f"recurring_transactions[{idx}]: invalid transaction_type.")
        ok_ch, resolved_ch, err_ch = resolve_and_validate_channel(pm, ch)
        if not ok_ch:
            errors.append(f"recurring_transactions[{idx}]: {err_ch}")
        if freq not in VALID_RECURRING_FREQS:
            errors.append(f"recurring_transactions[{idx}]: invalid recurrence_frequency.")
        if not sd:
            errors.append(f"recurring_transactions[{idx}]: invalid start_date.")
        if ed and sd and ed < sd:
            errors.append(f"recurring_transactions[{idx}]: end_date before start_date.")
        if status not in VALID_RECURRING_STATUSES:
            errors.append(f"recurring_transactions[{idx}]: invalid status.")

        cat_meta = _resolve_cat_meta(raw_cid)
        if not cat_meta:
            errors.append(f"recurring_transactions[{idx}]: referenced category '{raw_cid}' is missing.")
        elif ttype in TRANSACTION_TYPES and cat_meta["type"] not in ("both", ttype):
            errors.append(f"recurring_transactions[{idx}]: category type '{cat_meta['type']}' incompatible with '{ttype}'.")

        rec_key = (title.lower(), str(amt or "0.00"), ttype, freq, sd or "")
        if rec_key in seen_rec_keys:
            rec_skip_count += 1
        else:
            rec_new_count += 1
            seen_rec_keys.add(rec_key)

        clean_rec.append(
            {
                "id": str(r.get("id") or uuid.uuid4()),
                "title": title,
                "description": r.get("description"),
                "notes": r.get("notes"),
                "amount": str(amt or "0.00"),
                "transaction_type": ttype,
                "category_id": str(raw_cid or ""),
                "payment_method": pm,
                "transaction_channel": resolved_ch or ch,
                "recurrence_frequency": freq,
                "recurrence_interval": int(r.get("recurrence_interval") or 1),
                "recurrence_unit": str(r.get("recurrence_unit") or "months"),
                "start_date": sd,
                "end_date": ed,
                "next_due_date": _parse_iso_date_str(r.get("next_due_date")),
                "last_generated_date": _parse_iso_date_str(r.get("last_generated_date")),
                "generation_mode": "manual" if r.get("generation_mode") == "manual" else "auto",
                "reminder_days_before": r.get("reminder_days_before"),
                "status": status,
                "timezone": str(r.get("timezone") or "Asia/Kolkata"),
            }
        )

    # 4. Validate Transactions
    txn_new_count = 0
    txn_skip_count = 0
    clean_txns: list[dict[str, Any]] = []
    sample_txns: list[dict[str, Any]] = []
    seen_txn_keys: set[tuple[str, str, str, str, str, str]] = {
        (
            t["title"].strip().lower(),
            str(Decimal(t["amount"]).quantize(Decimal("0.01"))),
            t["transaction_type"],
            t["transaction_date"],
            t["payment_method"],
            str(t["category_id"]),
        )
        for t in existing["transactions"]
    }

    for idx, t in enumerate(in_txns):
        if len(errors) >= 25:
            break
        if not isinstance(t, dict):
            errors.append(f"transactions[{idx}]: must be an object.")
            continue
        title = str(t.get("title") or "").strip()
        amt = _parse_positive_amount(t.get("amount"))
        ttype = str(t.get("transaction_type") or "").strip()
        tdate = _parse_iso_date_str(t.get("transaction_date"))
        pm = str(t.get("payment_method") or "").strip()
        ch = t.get("transaction_channel")
        raw_cid = t.get("category_id")
        raw_rec_id = t.get("recurring_transaction_id")

        if not title or len(title) > 120:
            errors.append(f"transactions[{idx}]: invalid title.")
        if amt is None:
            errors.append(f"transactions[{idx}]: amount must be positive and within allowed bounds.")
        if ttype not in TRANSACTION_TYPES:
            errors.append(f"transactions[{idx}]: invalid transaction_type.")
        if not tdate:
            errors.append(f"transactions[{idx}]: invalid transaction_date.")
        ok_ch, resolved_ch, err_ch = resolve_and_validate_channel(pm, ch)
        if not ok_ch:
            errors.append(f"transactions[{idx}]: {err_ch}")

        cat_meta = _resolve_cat_meta(raw_cid)
        if not cat_meta:
            errors.append(f"transactions[{idx}]: referenced category '{raw_cid}' is missing.")
        elif ttype in TRANSACTION_TYPES and cat_meta["type"] not in ("both", ttype):
            errors.append(f"transactions[{idx}]: category type '{cat_meta['type']}' incompatible with '{ttype}'.")

        if raw_rec_id and str(raw_rec_id) not in valid_rec_ids:
            raw_rec_id = None

        resolved_cid = _resolved_db_cat_id(raw_cid) or str(raw_cid or "")
        txn_key = (title.lower(), str(amt or "0.00"), ttype, tdate or "", pm, resolved_cid)
        is_dup = txn_key in seen_txn_keys
        if is_dup:
            txn_skip_count += 1
        else:
            txn_new_count += 1
            seen_txn_keys.add(txn_key)

        if len(sample_txns) < 5:
            sample_txns.append(
                {
                    "title": title,
                    "transaction_type": ttype,
                    "amount": str(amt or "0.00"),
                    "transaction_date": tdate,
                    "category_name": cat_meta["name"] if cat_meta else "Unknown",
                    "duplicate": is_dup,
                }
            )

        clean_txns.append(
            {
                "category_id": str(raw_cid or ""),
                "recurring_transaction_id": str(raw_rec_id) if raw_rec_id else None,
                "title": title,
                "description": t.get("description"),
                "amount": str(amt or "0.00"),
                "transaction_type": ttype,
                "transaction_date": tdate,
                "payment_method": pm,
                "transaction_channel": resolved_ch or ch,
                "notes": t.get("notes"),
            }
        )

    # 5. Validate Report Preferences
    pref_new_count = 0
    pref_skip_count = 0
    clean_prefs: list[dict[str, Any]] = []
    seen_pref_keys: set[tuple[str, str, str]] = {
        (
            str(rp.get("frequency") or "monthly"),
            str(rp.get("report_type") or "complete"),
            str(rp.get("recipient_email") or "").lower(),
        )
        for rp in existing["report_preferences"]
    }
    for idx, rp in enumerate(in_prefs):
        if len(errors) >= 25:
            break
        if not isinstance(rp, dict):
            errors.append(f"report_preferences[{idx}]: must be an object.")
            continue
        freq = str(rp.get("frequency") or "monthly").strip()
        rtype = str(rp.get("report_type") or "complete").strip()
        rfmt = str(rp.get("report_format") or "pdf").strip()
        email = str(rp.get("recipient_email") or "").strip()

        if freq not in VALID_REPORT_FREQS:
            errors.append(f"report_preferences[{idx}]: invalid frequency.")
        if rtype not in VALID_REPORT_TYPES:
            errors.append(f"report_preferences[{idx}]: invalid report_type.")
        if rfmt not in VALID_REPORT_FORMATS:
            errors.append(f"report_preferences[{idx}]: invalid report_format.")
        if "@" not in email:
            errors.append(f"report_preferences[{idx}]: invalid recipient_email.")

        pk = (freq, rtype, email.lower())
        if pk in seen_pref_keys:
            pref_skip_count += 1
        else:
            pref_new_count += 1
            seen_pref_keys.add(pk)

        clean_prefs.append(
            {
                "enabled": bool(rp.get("enabled", False)),
                "frequency": freq,
                "report_type": rtype,
                "delivery_day": int(rp.get("delivery_day") or 1),
                "weekday": rp.get("weekday"),
                "day_of_month": rp.get("day_of_month"),
                "month_of_year": rp.get("month_of_year"),
                "delivery_time": str(rp.get("delivery_time") or "09:00:00"),
                "timezone": str(rp.get("timezone") or "Asia/Kolkata"),
                "recipient_email": email,
                "report_format": rfmt,
                "coverage_period": str(rp.get("coverage_period") or "previous_period"),
            }
        )

    if errors:
        raise SupabaseRestError(
            "INVALID_BACKUP",
            errors[0],
            400,
            details={"errors": errors},
        )

    total_duplicates = cat_skip_count + bud_skip_count + rec_skip_count + txn_skip_count + pref_skip_count
    warnings: list[str] = []
    if total_duplicates > 0:
        if conflict_mode == "skip":
            warnings.append(
                f"{total_duplicates} duplicate or overlapping record(s) already exist and will be skipped."
            )
        else:
            warnings.append(
                f"{total_duplicates} duplicate or overlapping record(s) conflict with existing data."
            )

    return {
        "valid": True,
        "backup_version": BACKUP_VERSION,
        "schema_version": schema_ver,
        "exported_at": exported_at,
        "conflict_mode": conflict_mode,
        "summary": {
            "categories": {"total": len(clean_cats), "to_import": cat_new_count, "duplicates_skipped": cat_skip_count},
            "budgets": {"total": len(clean_budgets), "to_import": bud_new_count, "duplicates_skipped": bud_skip_count},
            "recurring_transactions": {"total": len(clean_rec), "to_import": rec_new_count, "duplicates_skipped": rec_skip_count},
            "transactions": {"total": len(clean_txns), "to_import": txn_new_count, "duplicates_skipped": txn_skip_count},
            "report_preferences": {"total": len(clean_prefs), "to_import": pref_new_count, "duplicates_skipped": pref_skip_count},
        },
        "total_to_import": cat_new_count + bud_new_count + rec_new_count + txn_new_count + pref_new_count,
        "total_duplicates": total_duplicates,
        "warnings": warnings,
        "sample_transactions": sample_txns,
        "_normalized": {
            "categories": clean_cats,
            "budgets": clean_budgets,
            "recurring_transactions": clean_rec,
            "transactions": clean_txns,
            "report_preferences": clean_prefs,
        },
    }


def execute_backup_restore(
    user_ctx: dict[str, Any],
    raw_backup: dict[str, Any],
    *,
    conflict_mode: str = "skip",
    confirm: bool = False,
) -> dict[str, Any]:
    """Validate and atomically restore a Fintrace JSON backup inside a database transaction."""
    if not confirm:
        raise SupabaseRestError(
            "CONFIRMATION_REQUIRED",
            "Explicit restore confirmation is required before importing backup data.",
            400,
        )

    preview = validate_and_preview_backup(user_ctx, raw_backup, conflict_mode=conflict_mode)
    if conflict_mode == "error" and preview["total_duplicates"] > 0:
        raise SupabaseRestError(
            "BACKUP_CONFLICT",
            "Restore aborted because duplicate records exist and conflict_mode is set to 'error'.",
            409,
            details={"summary": preview["summary"]},
        )

    normalized = preview["_normalized"]
    service_token = get_service_role_token()

    result = rest_rpc(
        "restore_fintrace_backup_atomic",
        service_token,
        params={
            "p_user_id": user_ctx["id"],
            "p_categories": normalized["categories"],
            "p_budgets": normalized["budgets"],
            "p_recurring": normalized["recurring_transactions"],
            "p_transactions": normalized["transactions"],
            "p_report_preferences": normalized["report_preferences"],
            "p_conflict_mode": conflict_mode,
        },
    )
    logger.info("Backup restored user=%s result=%s", user_ctx["id"], result)
    from app.services.insights.context_loader import invalidate_user_insights_cache
    from app.services.notification_service import dispatch_notification_safe

    invalidate_user_insights_cache(user_ctx["id"])

    inserted_counts = (result or {}).get("inserted") or {}
    txn_added = inserted_counts.get("transactions", 0)
    dispatch_notification_safe(
        user_ctx,
        category="security",
        priority="success",
        event_type="security.backup_restored",
        title="Financial Backup Restored",
        message=f"Transactional backup import completed ({txn_added} transaction(s) restored cleanly).",
        related_entity_type="backup",
        action_url="/settings?tab=data",
        force_security=True,
        send_email=True,
    )
    return {
        "restored": True,
        "conflict_mode": conflict_mode,
        "result": result,
    }
