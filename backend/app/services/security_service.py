from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
import secrets
from typing import Any
from flask import current_app
from app.services.email_service import send_security_otp_email
from app.utils.supabase_rest import (
    SupabaseRestError,
    get_service_role_token,
    rest_get,
    rest_patch,
    rest_post,
    rest_rpc,
)

logger = logging.getLogger("fintrace.security")

OTP_PURPOSE_DELETE_ALL_EXPENSES = "DELETE_ALL_EXPENSES"
OTP_RATE_WINDOW_MINUTES = 15


def mask_email(email: str) -> str:
    """Mask an email address for UI display (e.g. ael***@gmail.com)."""
    cleaned = (email or "").strip()
    if "@" not in cleaned:
        return "***"
    local, domain = cleaned.split("@", 1)
    visible = local[:3] if len(local) >= 4 else local[:1]
    return f"{visible}***@{domain}"


def generate_six_digit_otp() -> str:
    """Generate a cryptographically secure 6-digit numeric OTP."""
    return f"{secrets.randbelow(1_000_000):06d}"


def compute_otp_hash(user_id: str, purpose: str, otp_code: str) -> str:
    """Compute keyed HMAC-SHA256 digest of the OTP bound to user_id and purpose."""
    secret = (
        current_app.config.get("OTP_HASH_SECRET")
        or current_app.config.get("SECRET_KEY")
        or ""
    ).strip()
    if not secret:
        raise RuntimeError("OTP hashing secret is not configured.")
    message = f"{user_id}:{purpose}:{otp_code}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def compute_auth_token_hash(raw_token: str) -> str:
    """Hash a short-lived server-issued authorization token before DB storage/lookup."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_hash_equals(left_hex: str, right_hex: str) -> bool:
    """Compare two hex digests in constant time."""
    return hmac.compare_digest(left_hex.lower(), right_hex.lower())


def _parse_iso_utc(raw_value: str | None) -> datetime | None:
    if not raw_value:
        return None
    normalized = str(raw_value).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _fetch_user_identity(user_ctx: dict[str, Any]) -> tuple[str, str]:
    """Resolve authenticated user's verified email and display name from Supabase profile/JWT."""
    email = (user_ctx.get("email") or "").strip()
    name = (user_ctx.get("full_name") or "").strip()
    try:
        rows, _ = rest_get(
            "profiles",
            user_ctx["access_token"],
            params=[
                ("id", f"eq.{user_ctx['id']}"),
                ("select", "email,full_name"),
                ("limit", "1"),
            ],
        )
        if rows:
            email = (rows[0].get("email") or email).strip()
            name = (rows[0].get("full_name") or name).strip()
    except SupabaseRestError:
        pass

    if not email or "@" not in email:
        raise SupabaseRestError(
            "USER_EMAIL_UNAVAILABLE",
            "Authenticated account does not have a valid registered email address.",
            400,
        )
    return email, (name or email.split("@")[0])


def request_otp_challenge(
    user_ctx: dict[str, Any],
    *,
    purpose: str = OTP_PURPOSE_DELETE_ALL_EXPENSES,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """
    Generate and email a single-use 6-digit OTP challenge bound to the authenticated
    user and purpose. Enforces resend cooldown, rate limits, and previous-challenge invalidation.
    """
    if purpose != OTP_PURPOSE_DELETE_ALL_EXPENSES:
        raise SupabaseRestError("INVALID_PURPOSE", "Unsupported security verification purpose.", 400)

    service_token = get_service_role_token()
    current_utc = now_utc or datetime.now(timezone.utc)
    if current_utc.tzinfo is None:
        current_utc = current_utc.replace(tzinfo=timezone.utc)

    expiry_seconds = int(current_app.config.get("OTP_EXPIRY_SECONDS") or 300)
    cooldown_seconds = int(current_app.config.get("OTP_RESEND_COOLDOWN_SECONDS") or 60)
    max_attempts = int(current_app.config.get("OTP_MAX_ATTEMPTS") or 5)
    max_resends = int(current_app.config.get("OTP_MAX_RESENDS") or 3)

    recipient_email, recipient_name = _fetch_user_identity(user_ctx)
    window_start = (current_utc - timedelta(minutes=OTP_RATE_WINDOW_MINUTES)).isoformat()

    recent_rows, _ = rest_get(
        "otp_verifications",
        service_token,
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("purpose", f"eq.{purpose}"),
            ("created_at", f"gte.{window_start}"),
            ("select", "id,last_sent_at,created_at,consumed_at,invalidated_at"),
            ("order", "created_at.desc"),
        ],
    )

    if recent_rows:
        latest_sent = _parse_iso_utc(recent_rows[0].get("last_sent_at") or recent_rows[0].get("created_at"))
        if latest_sent is not None:
            elapsed = (current_utc - latest_sent).total_seconds()
            if elapsed < cooldown_seconds:
                retry_after = max(1, int(cooldown_seconds - elapsed))
                raise SupabaseRestError(
                    "OTP_RESEND_COOLDOWN",
                    f"Please wait {retry_after} seconds before requesting a new verification code.",
                    429,
                    details={"retry_after_seconds": retry_after},
                )

    max_requests_in_window = 1 + max_resends
    if len(recent_rows) >= max_requests_in_window:
        raise SupabaseRestError(
            "OTP_RATE_LIMIT_EXCEEDED",
            "Maximum OTP resend limit reached. Please wait 15 minutes before trying again.",
            429,
            details={"max_requests": max_requests_in_window, "window_minutes": OTP_RATE_WINDOW_MINUTES},
        )

    # Invalidate any previously active challenges for this user + purpose before issuing a new one
    rest_patch(
        "otp_verifications",
        service_token,
        params={
            "user_id": f"eq.{user_ctx['id']}",
            "purpose": f"eq.{purpose}",
            "consumed_at": "is.null",
            "invalidated_at": "is.null",
        },
        json_body={"invalidated_at": current_utc.isoformat()},
    )

    otp_code = generate_six_digit_otp()
    otp_hash = compute_otp_hash(user_ctx["id"], purpose, otp_code)
    expires_at = current_utc + timedelta(seconds=expiry_seconds)
    resend_count = len(recent_rows)

    inserted = rest_post(
        "otp_verifications",
        service_token,
        json_body={
            "user_id": user_ctx["id"],
            "purpose": purpose,
            "otp_hash": otp_hash,
            "expires_at": expires_at.isoformat(),
            "attempts": 0,
            "max_attempts": max_attempts,
            "resend_count": resend_count,
            "last_sent_at": current_utc.isoformat(),
        },
    )
    if not inserted:
        raise SupabaseRestError("OTP_CREATION_FAILED", "Could not initialize OTP challenge.", 500)

    challenge = inserted[0]
    challenge_id = challenge["id"]

    try:
        send_security_otp_email(
            recipient_email=recipient_email,
            recipient_name=recipient_name,
            otp_code=otp_code,
            expires_minutes=max(1, expiry_seconds // 60),
            operation_label="Delete All Expense Transactions",
        )
    except Exception as exc:
        # Invalidate challenge immediately if email delivery fails so it can never authorize deletion
        try:
            rest_patch(
                "otp_verifications",
                service_token,
                params={"id": f"eq.{challenge_id}"},
                json_body={"invalidated_at": current_utc.isoformat()},
            )
        except Exception:
            pass
        logger.warning("OTP email delivery failed for user=%s challenge=%s", user_ctx["id"], challenge_id)
        if isinstance(exc, SupabaseRestError):
            raise SupabaseRestError(
                "OTP_EMAIL_DELIVERY_FAILED",
                exc.message,
                exc.status_code,
            ) from exc
        raise SupabaseRestError(
            "OTP_EMAIL_DELIVERY_FAILED",
            "Unable to deliver verification email. Expense deletion cannot proceed.",
            503,
        ) from exc

    logger.info("OTP challenge issued user=%s challenge=%s purpose=%s", user_ctx["id"], challenge_id, purpose)
    from app.services.notification_service import dispatch_notification_safe

    dispatch_notification_safe(
        user_ctx,
        category="security",
        priority="warning",
        event_type="security.otp_requested",
        title="Expense Deletion OTP Requested",
        message=f"A 6-digit security verification code was dispatched to {mask_email(recipient_email)} to authorize deleting all expenses.",
        related_entity_type="security",
        action_url="/settings?tab=data",
        force_security=True,
        now_utc=current_utc,
    )
    return {
        "challenge_id": challenge_id,
        "purpose": purpose,
        "masked_email": mask_email(recipient_email),
        "expires_at": expires_at.isoformat(),
        "expires_in_seconds": expiry_seconds,
        "resend_cooldown_seconds": cooldown_seconds,
        "max_attempts": max_attempts,
        "attempts_remaining": max_attempts,
        "resends_remaining": max(0, max_requests_in_window - (resend_count + 1)),
    }


def verify_otp_challenge(
    user_ctx: dict[str, Any],
    *,
    challenge_id: str,
    otp_code: str,
    purpose: str = OTP_PURPOSE_DELETE_ALL_EXPENSES,
) -> dict[str, Any]:
    """Verify 6-digit OTP atomically in PostgreSQL and issue short-lived authorization reference."""
    if purpose != OTP_PURPOSE_DELETE_ALL_EXPENSES:
        raise SupabaseRestError("INVALID_PURPOSE", "Unsupported verification purpose.", 400)

    service_token = get_service_role_token()
    auth_ttl = int(current_app.config.get("OTP_AUTH_TTL_SECONDS") or 300)
    otp_hash = compute_otp_hash(user_ctx["id"], purpose, otp_code)
    raw_token = secrets.token_urlsafe(32)
    auth_token_hash = compute_auth_token_hash(raw_token)

    rows = rest_rpc(
        "verify_otp_challenge_atomic",
        service_token,
        params={
            "p_challenge_id": challenge_id,
            "p_user_id": user_ctx["id"],
            "p_purpose": purpose,
            "p_otp_hash": otp_hash,
            "p_auth_token_hash": auth_token_hash,
            "p_auth_ttl_seconds": auth_ttl,
        },
    )
    outcome = rows[0] if isinstance(rows, list) and rows else (rows if isinstance(rows, dict) else {})
    if not outcome:
        raise SupabaseRestError("OTP_VERIFICATION_ERROR", "Unable to verify OTP challenge.", 500)

    if outcome.get("verified"):
        logger.info("OTP challenge verified user=%s challenge=%s", user_ctx["id"], challenge_id)
        return {
            "verified": True,
            "purpose": purpose,
            "authorization_id": f"{challenge_id}.{raw_token}",
            "expires_in_seconds": auth_ttl,
            "authorization_expires_at": outcome.get("authorization_expires_at"),
        }

    reason = outcome.get("reason") or "INVALID_OTP"
    attempts_used = int(outcome.get("attempts_used") or 0)
    max_attempts = int(outcome.get("max_attempts") or 5)
    attempts_remaining = max(0, max_attempts - attempts_used)

    if reason == "INVALID_OTP":
        raise SupabaseRestError(
            "INVALID_OTP",
            f"Invalid verification code. {attempts_remaining} attempt(s) remaining.",
            400,
            details={"attempts_remaining": attempts_remaining, "max_attempts": max_attempts},
        )
    if reason == "MAX_ATTEMPTS_EXCEEDED":
        raise SupabaseRestError(
            "MAX_ATTEMPTS_EXCEEDED",
            "Maximum incorrect OTP attempts reached. This challenge has been invalidated.",
            429,
            details={"attempts_remaining": 0, "max_attempts": max_attempts},
        )
    if reason == "OTP_EXPIRED":
        raise SupabaseRestError(
            "OTP_EXPIRED",
            "Verification code has expired. Please request a new code.",
            410,
        )
    if reason == "OTP_INVALIDATED":
        raise SupabaseRestError(
            "OTP_INVALIDATED",
            "This verification challenge is no longer active. Please request a new code.",
            410,
        )
    if reason in ("OTP_ALREADY_VERIFIED", "OTP_ALREADY_CONSUMED"):
        raise SupabaseRestError(
            reason,
            "This verification code has already been used.",
            409,
        )
    raise SupabaseRestError("OTP_NOT_FOUND", "Verification challenge not found.", 404)


def execute_delete_all_expenses(
    user_ctx: dict[str, Any],
    *,
    authorization_id: str,
) -> dict[str, Any]:
    """
    Atomically consume server-issued authorization and delete ONLY the authenticated
    user's expense transactions inside a single database transaction.
    """
    if "." not in (authorization_id or ""):
        raise SupabaseRestError("INVALID_AUTHORIZATION", "Invalid deletion authorization reference.", 403)
    challenge_id, raw_token = authorization_id.split(".", 1)

    service_token = get_service_role_token()
    auth_token_hash = compute_auth_token_hash(raw_token)

    rows = rest_rpc(
        "execute_delete_all_expenses_atomic",
        service_token,
        params={
            "p_user_id": user_ctx["id"],
            "p_challenge_id": challenge_id,
            "p_auth_token_hash": auth_token_hash,
            "p_purpose": OTP_PURPOSE_DELETE_ALL_EXPENSES,
        },
    )
    outcome = rows[0] if isinstance(rows, list) and rows else (rows if isinstance(rows, dict) else {})
    if not outcome:
        raise SupabaseRestError("DELETION_FAILED", "Unable to execute expense deletion.", 500)

    if outcome.get("deleted"):
        logger.info(
            "Expense ledger cleared user=%s deleted_count=%s preserved_income=%s",
            user_ctx["id"],
            outcome.get("deleted_expenses_count"),
            outcome.get("preserved_income_count"),
        )
        from app.services.insights.context_loader import invalidate_user_insights_cache
        from app.services.notification_service import dispatch_notification_safe

        invalidate_user_insights_cache(user_ctx["id"])

        deleted_cnt = int(outcome.get("deleted_expenses_count") or 0)
        dispatch_notification_safe(
            user_ctx,
            category="security",
            priority="critical",
            event_type="security.expenses_deleted",
            title="All Expense Transactions Deleted",
            message=f"{deleted_cnt} expense record(s) were permanently erased after OTP verification. Income, budgets, categories, and recurring schedules remain intact.",
            related_entity_type="security",
            action_url="/settings?tab=data",
            idempotency_key=f"exp-del:{challenge_id}",
            force_security=True,
            send_email=True,
        )
        return {
            "deleted": True,
            "deleted_expenses_count": int(outcome.get("deleted_expenses_count") or 0),
            "preserved_income_count": int(outcome.get("preserved_income_count") or 0),
            "executed_at": outcome.get("executed_at"),
            "message": "All expense transactions have been successfully deleted.",
        }

    reason = outcome.get("reason") or "INVALID_AUTHORIZATION"
    status_map = {
        "AUTHORIZATION_ALREADY_CONSUMED": (409, "Deletion authorization has already been consumed."),
        "AUTHORIZATION_EXPIRED": (410, "Deletion authorization has expired. Please restart OTP verification."),
        "AUTHORIZATION_INVALIDATED": (410, "Deletion authorization was invalidated. Please request a new OTP."),
        "OTP_NOT_VERIFIED": (403, "OTP verification must be completed before deleting expenses."),
        "INVALID_AUTHORIZATION": (403, "Invalid deletion authorization."),
    }
    status_code, msg = status_map.get(reason, (403, "Invalid deletion authorization."))
    raise SupabaseRestError(reason, msg, status_code)


def get_deletion_status(user_ctx: dict[str, Any]) -> dict[str, Any]:
    """Return safe summary of user's expense/income counts and latest OTP challenge state."""
    token = user_ctx["access_token"]
    service_token = get_service_role_token()
    recipient_email, _ = _fetch_user_identity(user_ctx)

    _, expense_total = rest_get(
        "transactions",
        token,
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("transaction_type", "eq.expense"),
            ("select", "id"),
            ("limit", "1"),
        ],
        count_exact=True,
    )
    _, income_total = rest_get(
        "transactions",
        token,
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("transaction_type", "eq.income"),
            ("select", "id"),
            ("limit", "1"),
        ],
        count_exact=True,
    )
    _, budget_total = rest_get(
        "budgets",
        token,
        params=[("user_id", f"eq.{user_ctx['id']}"), ("select", "id"), ("limit", "1")],
        count_exact=True,
    )
    _, recurring_total = rest_get(
        "recurring_transactions",
        token,
        params=[("user_id", f"eq.{user_ctx['id']}"), ("select", "id"), ("limit", "1")],
        count_exact=True,
    )

    now_utc = datetime.now(timezone.utc)
    cooldown_seconds = int(current_app.config.get("OTP_RESEND_COOLDOWN_SECONDS") or 60)
    max_resends = int(current_app.config.get("OTP_MAX_RESENDS") or 3)
    window_start = (now_utc - timedelta(minutes=OTP_RATE_WINDOW_MINUTES)).isoformat()

    recent_rows, _ = rest_get(
        "otp_verifications",
        service_token,
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("purpose", f"eq.{OTP_PURPOSE_DELETE_ALL_EXPENSES}"),
            ("created_at", f"gte.{window_start}"),
            ("select", "id,expires_at,attempts,max_attempts,last_sent_at,verified_at,consumed_at,invalidated_at"),
            ("order", "created_at.desc"),
        ],
    )

    last_consumed, _ = rest_get(
        "otp_verifications",
        service_token,
        params=[
            ("user_id", f"eq.{user_ctx['id']}"),
            ("purpose", f"eq.{OTP_PURPOSE_DELETE_ALL_EXPENSES}"),
            ("consumed_at", "not.is.null"),
            ("select", "consumed_at,deleted_expense_count"),
            ("order", "consumed_at.desc"),
            ("limit", "1"),
        ],
    )

    active_challenge = None
    cooldown_remaining = 0
    if recent_rows:
        latest = recent_rows[0]
        last_sent = _parse_iso_utc(latest.get("last_sent_at"))
        if last_sent:
            elapsed = (now_utc - last_sent).total_seconds()
            if elapsed < cooldown_seconds:
                cooldown_remaining = max(0, int(cooldown_seconds - elapsed))

        exp_dt = _parse_iso_utc(latest.get("expires_at"))
        if (
            not latest.get("consumed_at")
            and not latest.get("invalidated_at")
            and exp_dt is not None
            and exp_dt > now_utc
        ):
            active_challenge = {
                "challenge_id": latest["id"],
                "expires_at": latest["expires_at"],
                "verified": bool(latest.get("verified_at")),
                "attempts_used": int(latest.get("attempts") or 0),
                "max_attempts": int(latest.get("max_attempts") or 5),
            }

    return {
        "masked_email": mask_email(recipient_email),
        "counts": {
            "expenses": int(expense_total or 0),
            "income": int(income_total or 0),
            "budgets": int(budget_total or 0),
            "recurring_schedules": int(recurring_total or 0),
        },
        "active_challenge": active_challenge,
        "cooldown_remaining_seconds": cooldown_remaining,
        "resends_remaining": max(0, (1 + max_resends) - len(recent_rows)),
        "last_deletion": last_consumed[0] if last_consumed else None,
    }
