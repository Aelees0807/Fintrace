import logging
import uuid
from functools import wraps
from typing import Any
import jwt
from jwt import PyJWKClient
from flask import current_app, g, request
from app.utils.responses import error_response

logger = logging.getLogger("fintrace.auth")

ALLOWED_JWT_ALGORITHMS = {"ES256", "RS256", "HS256"}
_JWKS_CLIENTS: dict[str, PyJWKClient] = {}


def _get_jwks_client(jwks_url: str, anon_key: str) -> PyJWKClient:
    cache_key = f"{jwks_url}|{anon_key[:12]}"
    if cache_key not in _JWKS_CLIENTS:
        headers = {"apikey": anon_key} if anon_key else None
        _JWKS_CLIENTS[cache_key] = PyJWKClient(
            jwks_url,
            cache_keys=True,
            lifespan=300,
            headers=headers,
        )
    return _JWKS_CLIENTS[cache_key]


def verify_supabase_jwt(token: str) -> dict[str, Any]:
    """
    Cryptographically verify a Supabase access JWT.
    Supports asymmetric JWKS (ES256/RS256) and configured HS256 secrets.
    Rejects 'alg: none', expired tokens, wrong issuer, wrong audience, and malformed UUID subjects.
    """
    if not token or token.count(".") != 2:
        raise jwt.InvalidTokenError("Malformed JWT structure.")

    unverified_header = jwt.get_unverified_header(token)
    alg = unverified_header.get("alg")
    if not alg or alg not in ALLOWED_JWT_ALGORITHMS:
        raise jwt.InvalidAlgorithmError("Unsupported or insecure JWT algorithm.")

    issuer = current_app.config.get("SUPABASE_JWT_ISSUER")
    audience = current_app.config.get("SUPABASE_JWT_AUDIENCE")
    if not issuer or not audience:
        raise RuntimeError("Supabase JWT issuer and audience must be configured.")

    if alg in {"ES256", "RS256"}:
        jwks_url = current_app.config.get("SUPABASE_JWKS_URL")
        if not jwks_url:
            raise RuntimeError("SUPABASE_JWKS_URL must be configured for asymmetric JWT verification.")
        anon_key = current_app.config.get("SUPABASE_ANON_KEY", "")
        jwks_client = _get_jwks_client(jwks_url, anon_key)
        signing_key = jwks_client.get_signing_key_from_jwt(token).key
    else:
        signing_key = current_app.config.get("SUPABASE_JWT_SECRET")
        if not signing_key:
            raise RuntimeError("SUPABASE_JWT_SECRET is not configured for HS256 tokens.")

    payload = jwt.decode(
        token,
        signing_key,
        algorithms=[alg],
        audience=audience,
        issuer=issuer,
        options={"require": ["exp", "sub", "iss", "aud"]},
    )

    sub = payload.get("sub")
    try:
        user_uuid = str(uuid.UUID(str(sub)))
    except (ValueError, TypeError) as exc:
        raise jwt.InvalidTokenError("JWT subject must be a valid UUID.") from exc

    payload["sub"] = user_uuid
    return payload


def require_auth(fn):
    """Decorator protecting Flask routes using verified Supabase Bearer JWTs."""

    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        parts = auth_header.split(" ", 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            return error_response(
                code="UNAUTHORIZED",
                message="Missing or malformed Authorization Bearer token.",
                status_code=401,
            )

        token = parts[1].strip()
        try:
            claims = verify_supabase_jwt(token)
        except jwt.ExpiredSignatureError:
            return error_response(
                code="TOKEN_EXPIRED",
                message="Your session has expired. Please sign in again.",
                status_code=401,
            )
        except (jwt.PyJWTError, Exception) as exc:
            if isinstance(exc, RuntimeError):
                logger.error("Auth configuration error: %s", str(exc))
                return error_response(
                    code="AUTH_CONFIGURATION_ERROR",
                    message="Authentication verification is temporarily unavailable.",
                    status_code=500,
                )
            logger.warning("JWT verification failed: %s", type(exc).__name__)
            return error_response(
                code="INVALID_TOKEN",
                message="Invalid authentication token.",
                status_code=401,
            )

        user_meta = claims.get("user_metadata") or {}
        if user_meta.get("email_verified") is False:
            return error_response(
                code="EMAIL_NOT_VERIFIED",
                message="Email verification is required before accessing this resource.",
                status_code=403,
            )

        g.current_user = {
            "id": claims["sub"],
            "email": claims.get("email", ""),
            "access_token": token,
            "claims": claims,
        }
        return fn(*args, **kwargs)

    return wrapper
