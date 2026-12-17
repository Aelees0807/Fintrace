import os
from pathlib import Path
from urllib.parse import urlparse
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _normalize_supabase_root_url(raw_url: str) -> str:
    """Ensure SUPABASE_URL is the root project origin (strips paths like /rest/v1/)."""
    cleaned = (raw_url or "").strip()
    if not cleaned:
        return ""
    parsed = urlparse(cleaned)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    return cleaned.rstrip("/")


def _parse_origins(raw_origins: str, frontend_url: str) -> list[str]:
    origins = []
    for item in (raw_origins or "").split(","):
        origin = item.strip().rstrip("/")
        if origin and origin not in origins:
            origins.append(origin)
    if frontend_url:
        normalized_fe = frontend_url.strip().rstrip("/")
        if normalized_fe and normalized_fe not in origins:
            origins.append(normalized_fe)
    return origins or ["http://localhost:5173"]


class BaseConfig:
    """Environment-driven Flask configuration."""

    TESTING = False
    ENVIRONMENT = "development"
    SECRET_KEY = "dev-only-insecure-fallback-change-me"

    SUPABASE_URL = ""
    SUPABASE_ANON_KEY = ""
    SUPABASE_JWT_ISSUER = ""
    SUPABASE_JWT_AUDIENCE = "authenticated"
    SUPABASE_JWKS_URL = ""
    SUPABASE_JWT_SECRET = ""
    SUPABASE_SERVICE_ROLE_KEY = ""

    FRONTEND_URL = "http://localhost:5173"
    BACKEND_BASE_URL = "http://127.0.0.1:5000"
    CORS_ALLOWED_ORIGINS = ["http://localhost:5173"]
    RATELIMIT_STORAGE_URI = "memory://"
    RATELIMIT_HEADERS_ENABLED = True
    RESEND_API_KEY = ""
    REPORT_FROM_EMAIL = ""
    REPORT_FROM_NAME = "Fintrace"
    REPORT_STORAGE_DIR = str(BACKEND_DIR / "storage" / "reports")
    MAX_REPORT_BYTES = 15 * 1024 * 1024
    MAX_EMAIL_ATTACHMENT_BYTES = 5 * 1024 * 1024
    OTP_HASH_SECRET = ""
    OTP_EXPIRY_SECONDS = 300
    OTP_RESEND_COOLDOWN_SECONDS = 60
    OTP_MAX_ATTEMPTS = 5
    OTP_MAX_RESENDS = 3
    OTP_AUTH_TTL_SECONDS = 300
    MAX_BACKUP_BYTES = 5 * 1024 * 1024

    @classmethod
    def from_env(cls) -> dict:
        env_path = BACKEND_DIR / ".env"
        if env_path.exists():
            load_dotenv(env_path, override=False)

        environment = (os.getenv("ENVIRONMENT") or os.getenv("FLASK_ENV") or "development").strip()
        supabase_url = _normalize_supabase_root_url(os.getenv("SUPABASE_URL", ""))
        anon_key = (
            os.getenv("SUPABASE_ANON_KEY")
            or os.getenv("SUPABASE_PUBLISHABLE_KEY")
            or ""
        ).strip()

        jwt_issuer = (
            os.getenv("SUPABASE_JWT_ISSUER")
            or (f"{supabase_url}/auth/v1" if supabase_url else "")
        ).strip()
        jwt_audience = (os.getenv("SUPABASE_JWT_AUDIENCE") or "authenticated").strip()
        jwks_url = (
            os.getenv("SUPABASE_JWKS_URL")
            or (f"{supabase_url}/auth/v1/.well-known/jwks.json" if supabase_url else "")
        ).strip()

        frontend_url = (os.getenv("FRONTEND_URL") or "http://localhost:5173").strip()
        backend_base_url = (os.getenv("BACKEND_BASE_URL") or "http://127.0.0.1:5000").strip().rstrip("/")
        cors_origins = _parse_origins(os.getenv("CORS_ALLOWED_ORIGINS", ""), frontend_url)
        resend_from_email = (os.getenv("REPORT_FROM_EMAIL") or os.getenv("RESEND_FROM_EMAIL") or "").strip()
        report_storage_dir = (os.getenv("REPORT_STORAGE_DIR") or str(BACKEND_DIR / "storage" / "reports")).strip()

        secret_key = (os.getenv("FLASK_SECRET_KEY") or "").strip()
        if not secret_key:
            if environment == "production":
                raise RuntimeError("FLASK_SECRET_KEY must be set in production.")
            secret_key = cls.SECRET_KEY

        return {
            "ENVIRONMENT": environment,
            "SECRET_KEY": secret_key,
            "SUPABASE_URL": supabase_url,
            "SUPABASE_ANON_KEY": anon_key,
            "SUPABASE_JWT_ISSUER": jwt_issuer,
            "SUPABASE_JWT_AUDIENCE": jwt_audience,
            "SUPABASE_JWKS_URL": jwks_url,
            "SUPABASE_JWT_SECRET": (os.getenv("SUPABASE_JWT_SECRET") or "").strip(),
            "SUPABASE_SERVICE_ROLE_KEY": (os.getenv("SUPABASE_SERVICE_ROLE_KEY") or "").strip(),
            "FRONTEND_URL": frontend_url,
            "BACKEND_BASE_URL": backend_base_url,
            "CORS_ALLOWED_ORIGINS": cors_origins,
            "RATELIMIT_STORAGE_URI": (os.getenv("RATELIMIT_STORAGE_URI") or "memory://").strip(),
            "RATELIMIT_HEADERS_ENABLED": True,
            "RESEND_API_KEY": (os.getenv("RESEND_API_KEY") or "").strip(),
            "REPORT_FROM_EMAIL": resend_from_email,
            "REPORT_FROM_NAME": (os.getenv("REPORT_FROM_NAME") or "Fintrace").strip(),
            "REPORT_STORAGE_DIR": report_storage_dir,
            "MAX_REPORT_BYTES": int(os.getenv("MAX_REPORT_BYTES", str(15 * 1024 * 1024))),
            "MAX_EMAIL_ATTACHMENT_BYTES": int(os.getenv("MAX_EMAIL_ATTACHMENT_BYTES", str(5 * 1024 * 1024))),
            "OTP_HASH_SECRET": (os.getenv("OTP_HASH_SECRET") or secret_key).strip(),
            "OTP_EXPIRY_SECONDS": int(os.getenv("OTP_EXPIRY_SECONDS", "300")),
            "OTP_RESEND_COOLDOWN_SECONDS": int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "60")),
            "OTP_MAX_ATTEMPTS": int(os.getenv("OTP_MAX_ATTEMPTS", "5")),
            "OTP_MAX_RESENDS": int(os.getenv("OTP_MAX_RESENDS", "3")),
            "OTP_AUTH_TTL_SECONDS": int(os.getenv("OTP_AUTH_TTL_SECONDS", "300")),
            "MAX_BACKUP_BYTES": int(os.getenv("MAX_BACKUP_BYTES", str(5 * 1024 * 1024))),
        }
