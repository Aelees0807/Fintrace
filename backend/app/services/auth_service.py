import logging
from typing import Any, Literal, Optional
from zoneinfo import available_timezones
import httpx
from flask import current_app
from pydantic import BaseModel, ConfigDict, Field, field_validator

logger = logging.getLogger("fintrace.profile")

PROFILE_SELECT_FIELDS = (
    "id,full_name,email,avatar_url,currency,date_format,timezone,created_at,updated_at"
)
VALID_TIMEZONES = available_timezones()


class ProfileUpdateSchema(BaseModel):
    """Strict allowlist for user-editable profile fields (blocks ID/identity tampering)."""

    model_config = ConfigDict(extra="forbid")

    full_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    avatar_url: Optional[str] = Field(default=None, max_length=500)
    currency: Optional[str] = Field(default=None, pattern=r"^[A-Z]{3}$")
    date_format: Optional[
        Literal["DD MMM YYYY", "DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD"]
    ] = None
    timezone: Optional[str] = Field(default=None, min_length=1, max_length=64)

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        stripped = v.strip()
        if not stripped:
            raise ValueError("Full name cannot be blank.")
        return stripped

    @field_validator("avatar_url")
    @classmethod
    def validate_avatar_url(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v.strip() == "":
            return None
        cleaned = v.strip()
        if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
            raise ValueError("Avatar URL must start with http:// or https://.")
        return cleaned

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if cleaned not in VALID_TIMEZONES:
            raise ValueError("Invalid IANA timezone identifier.")
        return cleaned


class SupabaseProfileError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 502):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _user_scoped_headers(access_token: str) -> dict[str, str]:
    anon_key = current_app.config.get("SUPABASE_ANON_KEY", "")
    if not anon_key:
        raise SupabaseProfileError(
            code="SUPABASE_CONFIG_ERROR",
            message="SUPABASE_ANON_KEY is required for RLS-scoped Supabase requests.",
            status_code=500,
        )
    return {
        "apikey": anon_key,
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }


def _profiles_endpoint() -> str:
    base_url = current_app.config.get("SUPABASE_URL", "").rstrip("/")
    if not base_url:
        raise SupabaseProfileError(
            code="SUPABASE_CONFIG_ERROR",
            message="SUPABASE_URL is not configured.",
            status_code=500,
        )
    return f"{base_url}/rest/v1/profiles"


def _bootstrap_missing_profile(user_ctx: dict[str, Any]) -> None:
    """
    Safely initialize a missing profile row ONLY for the verified JWT user ID
    if an auth.users record existed prior to Phase 2 trigger deployment.
    """
    service_key = current_app.config.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not service_key:
        return

    claims = user_ctx.get("claims") or {}
    user_meta = claims.get("user_metadata") or {}
    payload = {
        "id": user_ctx["id"],
        "email": user_ctx.get("email", ""),
        "full_name": (user_meta.get("full_name") or "").strip()[:120],
    }

    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=ignore-duplicates",
    }
    resp = httpx.post(_profiles_endpoint(), headers=headers, json=payload, timeout=10.0)
    if resp.status_code not in (200, 201, 204, 409):
        logger.warning("Profile bootstrap returned unexpected status=%s", resp.status_code)


def get_current_user_profile(user_ctx: dict[str, Any]) -> dict[str, Any]:
    """Fetch authenticated user's profile via RLS-enforced Supabase REST call."""
    url = _profiles_endpoint()
    headers = _user_scoped_headers(user_ctx["access_token"])
    params = {"id": f"eq.{user_ctx['id']}", "select": PROFILE_SELECT_FIELDS}

    try:
        resp = httpx.get(url, headers=headers, params=params, timeout=10.0)
    except httpx.RequestError as exc:
        logger.error("Network error contacting Supabase profiles: %s", type(exc).__name__)
        raise SupabaseProfileError("UPSTREAM_UNAVAILABLE", "Unable to reach database service.", 503) from exc

    if resp.status_code == 401:
        raise SupabaseProfileError("UNAUTHORIZED", "Supabase rejected session token.", 401)
    if resp.status_code >= 400:
        logger.error("Supabase profile fetch failed with status=%s", resp.status_code)
        raise SupabaseProfileError("PROFILE_FETCH_FAILED", "Failed to load user profile.", 502)

    rows = resp.json()
    if not rows:
        _bootstrap_missing_profile(user_ctx)
        retry = httpx.get(url, headers=headers, params=params, timeout=10.0)
        rows = retry.json() if retry.status_code == 200 else []
        if not rows:
            raise SupabaseProfileError("PROFILE_NOT_FOUND", "User profile not found.", 404)

    return rows[0]


def update_current_user_profile(user_ctx: dict[str, Any], updates: dict[str, Any]) -> dict[str, Any]:
    """Update permitted profile fields via RLS-enforced PATCH request."""
    if not updates:
        raise SupabaseProfileError("EMPTY_UPDATE", "Provide at least one permitted field to update.", 400)

    url = _profiles_endpoint()
    headers = _user_scoped_headers(user_ctx["access_token"])
    headers["Prefer"] = "return=representation"
    params = {"id": f"eq.{user_ctx['id']}", "select": PROFILE_SELECT_FIELDS}

    try:
        resp = httpx.patch(url, headers=headers, params=params, json=updates, timeout=10.0)
    except httpx.RequestError as exc:
        logger.error("Network error updating Supabase profile: %s", type(exc).__name__)
        raise SupabaseProfileError("UPSTREAM_UNAVAILABLE", "Unable to reach database service.", 503) from exc

    if resp.status_code == 401:
        raise SupabaseProfileError("UNAUTHORIZED", "Supabase rejected session token.", 401)
    if resp.status_code == 400:
        raise SupabaseProfileError("VALIDATION_ERROR", "Profile update violated database constraints.", 400)
    if resp.status_code >= 400:
        logger.error("Supabase profile update failed with status=%s", resp.status_code)
        raise SupabaseProfileError("PROFILE_UPDATE_FAILED", "Failed to update user profile.", 502)

    rows = resp.json()
    if not rows:
        raise SupabaseProfileError("PROFILE_NOT_FOUND", "User profile not found.", 404)

    return rows[0]
