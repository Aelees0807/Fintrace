from flask import Blueprint, g, request
from pydantic import ValidationError
from app.extensions import limiter
from app.middleware.authentication import require_auth
from app.schemas.security import DeleteAllExpensesSchema
from app.schemas.transaction import TransactionCreateSchema, TransactionUpdateSchema
from app.services.security_service import execute_delete_all_expenses
from app.services.transaction_service import (
    create_transaction,
    delete_transaction,
    get_transaction_by_id,
    list_transactions,
    update_transaction,
)
from app.utils.responses import error_response, success_response
from app.utils.supabase_rest import SupabaseRestError

transactions_bp = Blueprint("transactions", __name__)


def _format_pydantic_errors(exc: ValidationError) -> dict[str, list[str]]:
    details: dict[str, list[str]] = {}
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", [])) or "body"
        details.setdefault(loc, []).append(err.get("msg", "Invalid value."))
    return details


@transactions_bp.get("/api/transactions")
@require_auth
def get_transactions():
    try:
        items, meta = list_transactions(g.current_user, request.args)
        return success_response(data=items, meta=meta)
    except SupabaseRestError as exc:
        return error_response(exc.code, exc.message, exc.status_code, exc.details)


@transactions_bp.get("/api/transactions/<uuid:transaction_id>")
@require_auth
def get_transaction(transaction_id):
    try:
        txn = get_transaction_by_id(g.current_user, str(transaction_id))
        return success_response(data=txn)
    except SupabaseRestError as exc:
        return error_response(exc.code, exc.message, exc.status_code, exc.details)


@transactions_bp.post("/api/transactions")
@require_auth
@limiter.limit("60 per minute")
def post_transaction():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response("INVALID_JSON", "Request body must be a valid JSON object.", 400)

    try:
        validated = TransactionCreateSchema.model_validate(payload)
    except ValidationError as exc:
        return error_response(
            "VALIDATION_ERROR",
            "Invalid transaction payload.",
            400,
            details=_format_pydantic_errors(exc),
        )

    try:
        created = create_transaction(g.current_user, validated)
        return success_response(data=created, status_code=201)
    except SupabaseRestError as exc:
        return error_response(exc.code, exc.message, exc.status_code, exc.details)


@transactions_bp.patch("/api/transactions/<uuid:transaction_id>")
@require_auth
@limiter.limit("60 per minute")
def patch_transaction(transaction_id):
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response("INVALID_JSON", "Request body must be a valid JSON object.", 400)

    try:
        validated = TransactionUpdateSchema.model_validate(payload)
    except ValidationError as exc:
        return error_response(
            "VALIDATION_ERROR",
            "Invalid transaction update payload.",
            400,
            details=_format_pydantic_errors(exc),
        )

    try:
        updated = update_transaction(g.current_user, str(transaction_id), validated)
        return success_response(data=updated)
    except SupabaseRestError as exc:
        return error_response(exc.code, exc.message, exc.status_code, exc.details)


@transactions_bp.delete("/api/transactions/<uuid:transaction_id>")
@require_auth
@limiter.limit("60 per minute")
def remove_transaction(transaction_id):
    try:
        result = delete_transaction(g.current_user, str(transaction_id))
        return success_response(data=result)
    except SupabaseRestError as exc:
        return error_response(exc.code, exc.message, exc.status_code, exc.details)


@transactions_bp.post("/api/transactions/delete-all-expenses")
@require_auth
@limiter.limit("5 per minute")
def post_delete_all_expenses():
    payload = request.get_json(silent=True)
    if payload is None or not isinstance(payload, dict):
        return error_response("INVALID_JSON", "Request body must be a valid JSON object.", 400)

    try:
        validated = DeleteAllExpensesSchema.model_validate(payload)
    except ValidationError as exc:
        return error_response(
            "VALIDATION_ERROR",
            "A valid server-issued authorization_id is required.",
            400,
            details=_format_pydantic_errors(exc),
        )

    try:
        result = execute_delete_all_expenses(
            g.current_user,
            authorization_id=validated.authorization_id,
        )
        return success_response(data=result)
    except SupabaseRestError as exc:
        return error_response(exc.code, exc.message, exc.status_code, exc.details)
