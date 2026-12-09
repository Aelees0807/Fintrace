from flask import g, request
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

cors = CORS()


def _rate_limit_key() -> str:
    """Key rate limits by authenticated user ID when available, else client IP."""
    current_user = getattr(g, "current_user", None)
    if current_user and current_user.get("id"):
        return f"user:{current_user['id']}"
    return get_remote_address()


limiter = Limiter(
    key_func=_rate_limit_key,
    default_limits=["120 per minute"],
    storage_uri="memory://",
)


def init_extensions(app) -> None:
    cors.init_app(
        app,
        resources={
            r"/api/*": {
                "origins": app.config["CORS_ALLOWED_ORIGINS"],
                "methods": ["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
                "allow_headers": ["Authorization", "Content-Type"],
                "supports_credentials": False,
            }
        },
    )
    limiter.init_app(app)
