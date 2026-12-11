import logging
import re
from typing import Any
import httpx
from flask import current_app

logger = logging.getLogger("fintrace.supabase_rest")


class SupabaseRestError(Exception):
    """Normalized error raised when Supabase PostgREST returns an error."""

    def __init__(self, code: str, message: str, status_code: int = 502, details: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


def _base_url() -> str:
    url = (current_app.config.get("SUPABASE_URL") or "").rstrip("/")
    if not url:
        raise SupabaseRestError("SUPABASE_CONFIG_ERROR", "SUPABASE_URL is not configured.", 500)
    return f"{url}/rest/v1"


def _headers(access_token: str, prefer: str | None = None) -> dict[str, str]:
    anon_key = current_app.config.get("SUPABASE_ANON_KEY", "")
    if not anon_key:
        raise SupabaseRestError("SUPABASE_CONFIG_ERROR", "SUPABASE_ANON_KEY is not configured.", 500)
    hdrs = {
        "apikey": anon_key,
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    if prefer:
        hdrs["Prefer"] = prefer
    return hdrs


def _parse_total_from_content_range(header_val: str | None) -> int | None:
    if not header_val or "/" not in header_val:
        return None
    total_part = header_val.split("/", 1)[1].strip()
    if total_part.isdigit():
        return int(total_part)
    return None


def _map_postgrest_error(resp: httpx.Response, default_message: str) -> SupabaseRestError:
    status = resp.status_code
    body = {}
    try:
        body = resp.json() if resp.content else {}
    except Exception:
        body = {}

    pg_code = str(body.get("code") or "")
    pg_msg = str(body.get("message") or "")

    if status == 401:
        return SupabaseRestError("UNAUTHORIZED", "Session expired or rejected by database.", 401)
    if pg_code == "23505":
        if "budget" in pg_msg.lower() or "overlapping" in pg_msg.lower():
            return SupabaseRestError(
                "OVERLAPPING_BUDGET",
                "An active budget already exists for this category and overlapping date range.",
                409,
            )
        return SupabaseRestError("CONFLICT", "A duplicate record already exists.", 409)
    if pg_code == "23503":
        if "transactions" in pg_msg.lower() or "category" in pg_msg.lower():
            return SupabaseRestError(
                "CATEGORY_IN_USE",
                "This category cannot be deleted while transactions still reference it.",
                409,
            )
        return SupabaseRestError("REFERENCE_ERROR", "Referenced record does not exist.", 400)
    if pg_code == "23514" or pg_code in ("22023", "22007"):
        return SupabaseRestError(
            "VALIDATION_ERROR",
            pg_msg or "Request violated database integrity constraints.",
            400,
        )
    if pg_code == "PGRST202":
        return SupabaseRestError(
            "ANALYTICS_MIGRATION_REQUIRED",
            "Analytics SQL functions are not installed yet. Please apply the Phase 5 SQL migration.",
            503,
        )
    if pg_code == "42501" or status == 403:
        return SupabaseRestError("FORBIDDEN", "You do not have permission for this action.", 403)

    if 400 <= status < 500:
        return SupabaseRestError("VALIDATION_ERROR", default_message, 400)

    logger.error("Supabase REST failure status=%s pg_code=%s", status, pg_code)
    return SupabaseRestError("UPSTREAM_ERROR", default_message, 502)


def sanitize_postgrest_search(raw_query: str) -> str:
    """Escape characters that alter PostgREST filter grammar."""
    cleaned = (raw_query or "").strip()
    # Remove PostgREST reserved grouping/wildcard breakers safely
    cleaned = re.sub(r"[(),\"'\\*]", " ", cleaned)
    return " ".join(cleaned.split())[:100]


def rest_get(
    table: str,
    access_token: str,
    *,
    params: dict[str, Any] | list[tuple[str, str]] | None = None,
    range_header: str | None = None,
    count_exact: bool = False,
) -> tuple[list[dict[str, Any]], int | None]:
    headers = _headers(access_token, prefer="count=exact" if count_exact else None)
    if range_header:
        headers["Range"] = range_header

    try:
        resp = httpx.get(f"{_base_url()}/{table}", headers=headers, params=params, timeout=10.0)
    except httpx.RequestError as exc:
        logger.error("Network error reading %s: %s", table, type(exc).__name__)
        raise SupabaseRestError("UPSTREAM_UNAVAILABLE", "Unable to reach database service.", 503) from exc

    if resp.status_code == 416:
        total = _parse_total_from_content_range(resp.headers.get("Content-Range"))
        return [], total if total is not None else 0

    if resp.status_code not in (200, 206):
        raise _map_postgrest_error(resp, f"Failed to fetch {table}.")

    total = _parse_total_from_content_range(resp.headers.get("Content-Range"))
    return resp.json(), total


def rest_post(
    table: str,
    access_token: str,
    *,
    json_body: dict[str, Any] | list[dict[str, Any]],
) -> list[dict[str, Any]]:
    headers = _headers(access_token, prefer="return=representation")
    try:
        resp = httpx.post(f"{_base_url()}/{table}", headers=headers, json=json_body, timeout=10.0)
    except httpx.RequestError as exc:
        logger.error("Network error inserting %s: %s", table, type(exc).__name__)
        raise SupabaseRestError("UPSTREAM_UNAVAILABLE", "Unable to reach database service.", 503) from exc

    if resp.status_code not in (200, 201):
        raise _map_postgrest_error(resp, f"Failed to create record in {table}.")

    return resp.json()


def rest_patch(
    table: str,
    access_token: str,
    *,
    params: dict[str, Any],
    json_body: dict[str, Any],
) -> list[dict[str, Any]]:
    headers = _headers(access_token, prefer="return=representation")
    try:
        resp = httpx.patch(
            f"{_base_url()}/{table}",
            headers=headers,
            params=params,
            json=json_body,
            timeout=10.0,
        )
    except httpx.RequestError as exc:
        logger.error("Network error updating %s: %s", table, type(exc).__name__)
        raise SupabaseRestError("UPSTREAM_UNAVAILABLE", "Unable to reach database service.", 503) from exc

    if resp.status_code not in (200, 204):
        raise _map_postgrest_error(resp, f"Failed to update record in {table}.")

    return resp.json() if resp.content else []


def rest_delete(
    table: str,
    access_token: str,
    *,
    params: dict[str, Any],
) -> list[dict[str, Any]]:
    headers = _headers(access_token, prefer="return=representation")
    try:
        resp = httpx.delete(f"{_base_url()}/{table}", headers=headers, params=params, timeout=10.0)
    except httpx.RequestError as exc:
        logger.error("Network error deleting from %s: %s", table, type(exc).__name__)
        raise SupabaseRestError("UPSTREAM_UNAVAILABLE", "Unable to reach database service.", 503) from exc

    if resp.status_code not in (200, 204):
        raise _map_postgrest_error(resp, f"Failed to delete record from {table}.")

    return resp.json() if resp.content else []


def rest_rpc(
    function_name: str,
    access_token: str,
    *,
    params: dict[str, Any] | None = None,
) -> Any:
    """Invoke a PostgreSQL RPC function via PostgREST under the caller's JWT."""
    headers = _headers(access_token)
    try:
        resp = httpx.post(
            f"{_base_url()}/rpc/{function_name}",
            headers=headers,
            json=params or {},
            timeout=10.0,
        )
    except httpx.RequestError as exc:
        logger.error("Network error calling rpc/%s: %s", function_name, type(exc).__name__)
        raise SupabaseRestError("UPSTREAM_UNAVAILABLE", "Unable to reach database service.", 503) from exc

    if resp.status_code not in (200, 204):
        raise _map_postgrest_error(resp, f"Failed to execute {function_name}.")

    return resp.json() if resp.content else []


def get_service_role_token() -> str:
    """Return configured Supabase service role key strictly for CLI/worker jobs."""
    key = (current_app.config.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    if not key:
        raise SupabaseRestError(
            "SERVICE_ROLE_MISSING",
            "SUPABASE_SERVICE_ROLE_KEY is required for background worker execution.",
            500,
        )
    return key
