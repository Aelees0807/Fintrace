from datetime import date
from decimal import Decimal
import math
from typing import Any
import uuid
from app.schemas.transaction import TransactionCreateSchema, TransactionUpdateSchema
from app.utils.constants import (
    PAYMENT_METHODS,
    PAYMENT_METHOD_CHANNEL_MAP,
    TRANSACTION_CHANNELS,
    TRANSACTION_TYPES,
    resolve_and_validate_channel,
)
from app.utils.supabase_rest import (
    SupabaseRestError,
    rest_delete,
    rest_get,
    rest_patch,
    rest_post,
    sanitize_postgrest_search,
)

TRANSACTION_SELECT = (
    "id,user_id,category_id,recurring_transaction_id,title,description,amount,transaction_type,"
    "transaction_date,payment_method,transaction_channel,notes,created_at,updated_at,"
    "category:categories(id,name,icon,color,type,is_default)"
)

SORT_COLUMNS = {
    "transaction_date": "transaction_date",
    "amount": "amount",
    "created_at": "created_at",
}


def _serialize_transaction(row: dict[str, Any]) -> dict[str, Any]:
    amount_dec = Decimal(str(row["amount"])).quantize(Decimal("0.01"))
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "category_id": row["category_id"],
        "recurring_transaction_id": row.get("recurring_transaction_id"),
        "category": row.get("category"),
        "title": row["title"],
        "description": row.get("description"),
        "amount": str(amount_dec),
        "transaction_type": row["transaction_type"],
        "transaction_date": row["transaction_date"],
        "payment_method": row["payment_method"],
        "transaction_channel": row["transaction_channel"],
        "notes": row.get("notes"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def _validate_iso_date(raw: str | None, field_name: str) -> str | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip()).isoformat()
    except ValueError as exc:
        raise SupabaseRestError("VALIDATION_ERROR", f"Invalid {field_name}; expected YYYY-MM-DD.", 400) from exc


def _validate_uuid_param(raw: str | None, field_name: str) -> str | None:
    if not raw:
        return None
    try:
        return str(uuid.UUID(raw.strip()))
    except ValueError as exc:
        raise SupabaseRestError("VALIDATION_ERROR", f"Invalid {field_name} UUID.", 400) from exc


def _verify_category_access(
    user_ctx: dict[str, Any],
    category_id: str,
    transaction_type: str,
) -> dict[str, Any]:
    rows, _ = rest_get(
        "categories",
        user_ctx["access_token"],
        params=[
            ("id", f"eq.{category_id}"),
            ("select", "id,user_id,name,type,is_default"),
        ],
    )
    if not rows:
        raise SupabaseRestError(
            "INVALID_CATEGORY",
            "Selected category does not exist or is not accessible to your account.",
            400,
        )

    cat = rows[0]
    if not (cat.get("is_default") or cat.get("user_id") == user_ctx["id"]):
        raise SupabaseRestError("INVALID_CATEGORY", "Selected category is not accessible.", 403)

    if cat["type"] not in ("both", transaction_type):
        raise SupabaseRestError(
            "INCOMPATIBLE_CATEGORY",
            f"Category '{cat['name']}' is for '{cat['type']}' and cannot be assigned to a '{transaction_type}' transaction.",
            400,
        )
    return cat


def list_transactions(user_ctx: dict[str, Any], query: dict[str, str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    try:
        page = max(1, int(query.get("page", 1)))
        per_page = int(query.get("per_page", 10))
    except (TypeError, ValueError) as exc:
        raise SupabaseRestError("VALIDATION_ERROR", "Pagination parameters must be integers.", 400) from exc

    if per_page < 1 or per_page > 100:
        raise SupabaseRestError("VALIDATION_ERROR", "per_page must be between 1 and 100.", 400)

    sort_by_key = query.get("sort_by") or "transaction_date"
    if sort_by_key not in SORT_COLUMNS:
        raise SupabaseRestError("VALIDATION_ERROR", "Invalid sort_by column.", 400)

    sort_order = (query.get("sort_order") or "desc").lower()
    if sort_order not in ("asc", "desc"):
        raise SupabaseRestError("VALIDATION_ERROR", "sort_order must be 'asc' or 'desc'.", 400)

    params: list[tuple[str, str]] = [
        ("select", TRANSACTION_SELECT),
        ("user_id", f"eq.{user_ctx['id']}"),
    ]

    txn_type = query.get("transaction_type") or query.get("type")
    if txn_type:
        if txn_type not in TRANSACTION_TYPES:
            raise SupabaseRestError("VALIDATION_ERROR", "Invalid transaction_type filter.", 400)
        params.append(("transaction_type", f"eq.{txn_type}"))

    cat_id = _validate_uuid_param(query.get("category_id"), "category_id")
    if cat_id:
        params.append(("category_id", f"eq.{cat_id}"))

    payment_method = query.get("payment_method")
    if payment_method:
        if payment_method not in PAYMENT_METHODS:
            raise SupabaseRestError("VALIDATION_ERROR", "Invalid payment_method filter.", 400)
        params.append(("payment_method", f"eq.{payment_method}"))

    channel = query.get("transaction_channel") or query.get("channel")
    if channel:
        if channel not in TRANSACTION_CHANNELS:
            raise SupabaseRestError("VALIDATION_ERROR", "Invalid transaction_channel filter.", 400)
        params.append(("transaction_channel", f"eq.{channel}"))

    start_date = _validate_iso_date(query.get("start_date"), "start_date")
    end_date = _validate_iso_date(query.get("end_date"), "end_date")
    if start_date and end_date and end_date < start_date:
        raise SupabaseRestError("VALIDATION_ERROR", "end_date cannot be earlier than start_date.", 400)
    if start_date:
        params.append(("transaction_date", f"gte.{start_date}"))
    if end_date:
        params.append(("transaction_date", f"lte.{end_date}"))

    search_q = sanitize_postgrest_search(query.get("q", ""))
    if search_q:
        params.append(
            ("or", f"(title.ilike.*{search_q}*,description.ilike.*{search_q}*,notes.ilike.*{search_q}*)")
        )

    sort_col = SORT_COLUMNS[sort_by_key]
    order_clause = f"{sort_col}.{sort_order},created_at.desc" if sort_col != "created_at" else f"created_at.{sort_order}"
    params.append(("order", order_clause))

    offset = (page - 1) * per_page
    range_header = f"{offset}-{offset + per_page - 1}"

    rows, total = rest_get(
        "transactions",
        user_ctx["access_token"],
        params=params,
        range_header=range_header,
        count_exact=True,
    )

    total_count = total if total is not None else len(rows)
    total_pages = max(1, math.ceil(total_count / per_page)) if total_count > 0 else 1

    items = [_serialize_transaction(r) for r in rows]
    meta = {
        "page": page,
        "per_page": per_page,
        "total": total_count,
        "total_pages": total_pages,
    }
    return items, meta


def get_transaction_by_id(user_ctx: dict[str, Any], transaction_id: str) -> dict[str, Any]:
    rows, _ = rest_get(
        "transactions",
        user_ctx["access_token"],
        params=[
            ("id", f"eq.{transaction_id}"),
            ("user_id", f"eq.{user_ctx['id']}"),
            ("select", TRANSACTION_SELECT),
        ],
    )
    if not rows:
        raise SupabaseRestError("NOT_FOUND", "Transaction not found.", 404)
    return _serialize_transaction(rows[0])


def create_transaction(user_ctx: dict[str, Any], schema: TransactionCreateSchema) -> dict[str, Any]:
    if schema.transaction_channel is None:
        raise SupabaseRestError(
            "VALIDATION_ERROR",
            "transaction_channel is required ('online' or 'offline').",
            400,
        )

    ok, resolved_channel, err_msg = resolve_and_validate_channel(
        schema.payment_method,
        schema.transaction_channel,
    )
    if not ok or not resolved_channel:
        raise SupabaseRestError("INVALID_PAYMENT_CHANNEL", err_msg or "Invalid payment-channel combination.", 400)

    _verify_category_access(user_ctx, schema.category_id, schema.transaction_type)

    insert_payload = {
        "user_id": user_ctx["id"],
        "category_id": schema.category_id,
        "title": schema.title,
        "description": schema.description,
        "amount": str(schema.amount),
        "transaction_type": schema.transaction_type,
        "transaction_date": schema.transaction_date.isoformat(),
        "payment_method": schema.payment_method,
        "transaction_channel": resolved_channel,
        "notes": schema.notes,
    }

    created = rest_post("transactions", user_ctx["access_token"], json_body=insert_payload)
    from app.services.budget_service import sync_budget_alerts_safe
    from app.services.insights.context_loader import invalidate_user_insights_cache
    from app.services.notification_service import dispatch_notification_safe

    sync_budget_alerts_safe(user_ctx)
    invalidate_user_insights_cache(user_ctx["id"])
    created_item = get_transaction_by_id(user_ctx, created[0]["id"])
    kind_label = "Income" if schema.transaction_type == "income" else "Expense"
    dispatch_notification_safe(
        user_ctx,
        category="transactions",
        priority="success",
        event_type=f"transaction.{schema.transaction_type}_added",
        title=f"{kind_label} Recorded: {schema.title}",
        message=f"₹{schema.amount} recorded under {created_item.get('category', {}).get('name', 'Category')} on {schema.transaction_date.isoformat()}.",
        related_entity_type="transaction",
        related_entity_id=created_item["id"],
        action_url="/transactions",
    )
    return created_item


def update_transaction(
    user_ctx: dict[str, Any],
    transaction_id: str,
    schema: TransactionUpdateSchema,
) -> dict[str, Any]:
    existing = get_transaction_by_id(user_ctx, transaction_id)
    updates = schema.model_dump(exclude_unset=True)
    if not updates:
        raise SupabaseRestError("EMPTY_UPDATE", "Provide at least one field to update.", 400)

    next_type = updates.get("transaction_type", existing["transaction_type"])
    next_category = updates.get("category_id", existing["category_id"])
    next_method = updates.get("payment_method", existing["payment_method"])

    # If payment_method changed to a predefined method and caller omitted transaction_channel,
    # recalculate channel automatically; if caller supplied an explicit channel, validate strictly.
    if "transaction_channel" in updates and updates["transaction_channel"] is not None:
        next_channel = updates["transaction_channel"]
    elif "payment_method" in updates and PAYMENT_METHOD_CHANNEL_MAP.get(next_method) is not None:
        next_channel = PAYMENT_METHOD_CHANNEL_MAP[next_method]
        updates["transaction_channel"] = next_channel
    else:
        next_channel = existing["transaction_channel"]

    ok, resolved_channel, err_msg = resolve_and_validate_channel(next_method, next_channel)
    if not ok or not resolved_channel:
        raise SupabaseRestError("INVALID_PAYMENT_CHANNEL", err_msg or "Invalid payment-channel combination.", 400)

    if "payment_method" in updates or "transaction_channel" in updates:
        updates["transaction_channel"] = resolved_channel

    if "category_id" in updates or "transaction_type" in updates:
        _verify_category_access(user_ctx, next_category, next_type)

    db_payload: dict[str, Any] = {}
    for k, v in updates.items():
        if k == "amount" and v is not None:
            db_payload[k] = str(v)
        elif k == "transaction_date" and v is not None:
            db_payload[k] = v.isoformat()
        else:
            db_payload[k] = v

    patched = rest_patch(
        "transactions",
        user_ctx["access_token"],
        params={"id": f"eq.{transaction_id}", "user_id": f"eq.{user_ctx['id']}"},
        json_body=db_payload,
    )
    if not patched:
        raise SupabaseRestError("NOT_FOUND", "Transaction not found.", 404)

    from app.services.budget_service import sync_budget_alerts_safe
    from app.services.insights.context_loader import invalidate_user_insights_cache
    from app.services.notification_service import dispatch_notification_safe

    sync_budget_alerts_safe(user_ctx)
    invalidate_user_insights_cache(user_ctx["id"])
    updated_item = get_transaction_by_id(user_ctx, transaction_id)
    dispatch_notification_safe(
        user_ctx,
        category="transactions",
        priority="informational",
        event_type="transaction.updated",
        title=f"Transaction Updated: {updated_item['title']}",
        message=f"Updated amount ₹{updated_item['amount']} ({updated_item['transaction_type']}) for {updated_item['transaction_date']}.",
        related_entity_type="transaction",
        related_entity_id=transaction_id,
        action_url="/transactions",
        is_optional_activity=True,
    )
    return updated_item


def delete_transaction(user_ctx: dict[str, Any], transaction_id: str) -> dict[str, Any]:
    deleted = rest_delete(
        "transactions",
        user_ctx["access_token"],
        params={"id": f"eq.{transaction_id}", "user_id": f"eq.{user_ctx['id']}"},
    )
    if not deleted:
        raise SupabaseRestError("NOT_FOUND", "Transaction not found.", 404)
    from app.services.budget_service import sync_budget_alerts_safe
    from app.services.insights.context_loader import invalidate_user_insights_cache
    from app.services.notification_service import dispatch_notification_safe

    sync_budget_alerts_safe(user_ctx)
    invalidate_user_insights_cache(user_ctx["id"])
    dispatch_notification_safe(
        user_ctx,
        category="transactions",
        priority="informational",
        event_type="transaction.deleted",
        title="Transaction Deleted",
        message="A transaction was removed from your ledger and analytics were updated.",
        related_entity_type="transaction",
        related_entity_id=transaction_id,
        action_url="/transactions",
        is_optional_activity=True,
    )
    return {"deleted_id": transaction_id}
