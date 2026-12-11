from decimal import Decimal
from typing import Any
from app.schemas.category import CategoryCreateSchema, CategoryUpdateSchema
from app.utils.constants import CATEGORY_TYPES
from app.utils.supabase_rest import SupabaseRestError, rest_delete, rest_get, rest_patch, rest_post

CATEGORY_FIELDS = "id,user_id,name,icon,color,type,is_default,created_at,updated_at"


def _serialize_category(
    row: dict[str, Any],
    count: int = 0,
    total_amount: Decimal = Decimal("0.00"),
) -> dict[str, Any]:
    return {
        "id": row["id"],
        "user_id": row.get("user_id"),
        "name": row["name"],
        "icon": row.get("icon", "circle-dot"),
        "color": row.get("color", "#64748B"),
        "type": row["type"],
        "is_default": bool(row.get("is_default", False)),
        "transaction_count": count,
        "total_amount": str(total_amount.quantize(Decimal("0.01"))),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def list_categories(user_ctx: dict[str, Any], type_filter: str | None = None) -> list[dict[str, Any]]:
    if type_filter and type_filter not in CATEGORY_TYPES:
        raise SupabaseRestError("VALIDATION_ERROR", "Invalid category type filter.", 400)

    params: list[tuple[str, str]] = [
        ("select", CATEGORY_FIELDS),
        ("order", "is_default.desc,name.asc"),
    ]
    rows, _ = rest_get("categories", user_ctx["access_token"], params=params)

    # Fetch user's transaction amounts for accurate Decimal count/sum per category
    txn_rows, _ = rest_get(
        "transactions",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("select", "category_id,amount"),
        ],
    )

    stats: dict[str, dict[str, Any]] = {}
    for t in txn_rows:
        cid = t["category_id"]
        if cid not in stats:
            stats[cid] = {"count": 0, "total": Decimal("0.00")}
        stats[cid]["count"] += 1
        stats[cid]["total"] += Decimal(str(t["amount"]))

    result = []
    for row in rows:
        if type_filter and type_filter != "both" and row["type"] not in (type_filter, "both"):
            continue
        if type_filter == "both" and row["type"] != "both":
            continue
        st = stats.get(row["id"], {"count": 0, "total": Decimal("0.00")})
        result.append(_serialize_category(row, st["count"], st["total"]))

    return result


def _types_overlap(t1: str, t2: str) -> bool:
    return t1 == t2 or t1 == "both" or t2 == "both"


def _check_duplicate_category(
    user_ctx: dict[str, Any],
    name: str,
    cat_type: str,
    exclude_id: str | None = None,
) -> None:
    existing, _ = rest_get(
        "categories",
        user_ctx["access_token"],
        params=[("select", "id,name,type")],
    )
    target_lower = name.strip().lower()
    for row in existing:
        if exclude_id and row["id"] == exclude_id:
            continue
        if row["name"].strip().lower() == target_lower and _types_overlap(row["type"], cat_type):
            raise SupabaseRestError(
                "DUPLICATE_CATEGORY",
                f"A category named '{name.strip()}' already exists for this type.",
                409,
            )


def create_category(user_ctx: dict[str, Any], schema: CategoryCreateSchema) -> dict[str, Any]:
    _check_duplicate_category(user_ctx, schema.name, schema.type)

    created = rest_post(
        "categories",
        user_ctx["access_token"],
        json_body={
            "user_id": user_ctx["id"],
            "name": schema.name,
            "icon": schema.icon,
            "color": schema.color,
            "type": schema.type,
            "is_default": False,
        },
    )
    return _serialize_category(created[0], 0, Decimal("0.00"))


def _get_owned_custom_category(user_ctx: dict[str, Any], category_id: str) -> dict[str, Any]:
    rows, _ = rest_get(
        "categories",
        user_ctx["access_token"],
        params=[("id", f"eq.{category_id}"), ("select", CATEGORY_FIELDS)],
    )
    if not rows:
        raise SupabaseRestError("NOT_FOUND", "Category not found.", 404)

    cat = rows[0]
    if cat.get("is_default"):
        raise SupabaseRestError("FORBIDDEN", "Global default categories cannot be modified or deleted.", 403)
    if cat.get("user_id") != user_ctx["id"]:
        raise SupabaseRestError("NOT_FOUND", "Category not found.", 404)
    return cat


def update_category(
    user_ctx: dict[str, Any],
    category_id: str,
    schema: CategoryUpdateSchema,
) -> dict[str, Any]:
    existing = _get_owned_custom_category(user_ctx, category_id)
    updates = schema.model_dump(exclude_unset=True)
    if not updates:
        raise SupabaseRestError("EMPTY_UPDATE", "Provide at least one category field to update.", 400)

    next_name = updates.get("name", existing["name"])
    next_type = updates.get("type", existing["type"])
    _check_duplicate_category(user_ctx, next_name, next_type, exclude_id=category_id)

    updated = rest_patch(
        "categories",
        user_ctx["access_token"],
        params={"id": f"eq.{category_id}", "user_id": f"eq.{user_ctx['id']}"},
        json_body=updates,
    )
    if not updated:
        raise SupabaseRestError("NOT_FOUND", "Category not found.", 404)

    # Recompute stats for the updated category
    txn_rows, _ = rest_get(
        "transactions",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("category_id", f"eq.{category_id}"),
            ("select", "amount"),
        ],
    )
    total = sum((Decimal(str(t["amount"])) for t in txn_rows), Decimal("0.00"))
    return _serialize_category(updated[0], len(txn_rows), total)


def delete_category(
    user_ctx: dict[str, Any],
    category_id: str,
    reassign_to: str | None = None,
) -> dict[str, Any]:
    existing = _get_owned_custom_category(user_ctx, category_id)

    linked_txns, _ = rest_get(
        "transactions",
        user_ctx["access_token"],
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("category_id", f"eq.{category_id}"),
            ("select", "id,transaction_type"),
        ],
    )
    txn_count = len(linked_txns)

    reassigned_count = 0
    if txn_count > 0:
        if not reassign_to:
            raise SupabaseRestError(
                "CATEGORY_IN_USE",
                f"Category '{existing['name']}' is used by {txn_count} transaction(s). Reassign them to another category before deleting.",
                409,
                details={"transaction_count": txn_count},
            )

        if reassign_to == category_id:
            raise SupabaseRestError(
                "VALIDATION_ERROR",
                "Cannot reassign transactions to the category being deleted.",
                400,
            )

        target_rows, _ = rest_get(
            "categories",
            user_ctx["access_token"],
            params=[("id", f"eq.{reassign_to}"), ("select", CATEGORY_FIELDS)],
        )
        if not target_rows:
            raise SupabaseRestError("INVALID_CATEGORY", "Target reassignment category not found.", 400)

        target_cat = target_rows[0]
        if not (target_cat.get("is_default") or target_cat.get("user_id") == user_ctx["id"]):
            raise SupabaseRestError("INVALID_CATEGORY", "Target reassignment category is not accessible.", 403)

        needed_types = {t["transaction_type"] for t in linked_txns}
        if target_cat["type"] != "both" and not needed_types.issubset({target_cat["type"]}):
            raise SupabaseRestError(
                "INCOMPATIBLE_CATEGORY",
                f"Target category '{target_cat['name']}' is not compatible with all affected transactions.",
                400,
            )

        patched = rest_patch(
            "transactions",
            user_ctx["access_token"],
            params={"category_id": f"eq.{category_id}", "user_id": f"eq.{user_ctx['id']}"},
            json_body={"category_id": reassign_to},
        )
        reassigned_count = len(patched)

    deleted = rest_delete(
        "categories",
        user_ctx["access_token"],
        params={"id": f"eq.{category_id}", "user_id": f"eq.{user_ctx['id']}"},
    )
    if not deleted:
        raise SupabaseRestError("NOT_FOUND", "Category not found.", 404)

    return {
        "deleted_id": category_id,
        "reassigned_count": reassigned_count,
        "reassigned_to": reassign_to if reassigned_count > 0 else None,
    }
