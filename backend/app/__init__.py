import logging
from flask import Flask
from app.config import BaseConfig
from app.errors.handlers import register_error_handlers
from app.extensions import init_extensions
from app.routes.health import health_bp
from app.routes.users import users_bp
from app.routes.categories import categories_bp
from app.routes.transactions import transactions_bp
from app.routes.analytics import analytics_bp
from app.routes.budgets import budgets_bp
from app.routes.recurring_transactions import recurring_bp
from app.routes.reports import reports_bp
from app.routes.security import security_bp
from app.routes.data_management import data_management_bp
from app.routes.notifications import notifications_bp
from app.routes.insights import insights_bp


def _configure_logging(app: Flask) -> None:
    level = logging.DEBUG if app.config.get("ENVIRONMENT") == "development" else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    # Prevent noisy HTTP client logs from leaking Authorization headers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)

    if test_config is not None:
        app.config.from_mapping(
            {
                "TESTING": True,
                "ENVIRONMENT": "test",
                "SECRET_KEY": "test-secret-key",
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_ANON_KEY": "test-anon-key",
                "SUPABASE_JWT_ISSUER": "https://example.supabase.co/auth/v1",
                "SUPABASE_JWT_AUDIENCE": "authenticated",
                "SUPABASE_JWKS_URL": "https://example.supabase.co/auth/v1/.well-known/jwks.json",
                "SUPABASE_JWT_SECRET": "",
                "SUPABASE_SERVICE_ROLE_KEY": "",
                "FRONTEND_URL": "http://localhost:5173",
                "BACKEND_BASE_URL": "http://127.0.0.1:5000",
                "CORS_ALLOWED_ORIGINS": ["http://localhost:5173"],
                "RATELIMIT_STORAGE_URI": "memory://",
                "RATELIMIT_HEADERS_ENABLED": True,
                "RESEND_API_KEY": "",
                "REPORT_FROM_EMAIL": "",
                "REPORT_FROM_NAME": "Fintrace",
                "REPORT_STORAGE_DIR": "",
                "MAX_REPORT_BYTES": 15 * 1024 * 1024,
                "MAX_EMAIL_ATTACHMENT_BYTES": 5 * 1024 * 1024,
            }
        )
        app.config.update(test_config)
    else:
        app.config.from_mapping(BaseConfig.from_env())

    _configure_logging(app)
    init_extensions(app)
    register_error_handlers(app)

    app.register_blueprint(health_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(categories_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(budgets_bp)
    app.register_blueprint(recurring_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(security_bp)
    app.register_blueprint(data_management_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(insights_bp)

    @app.after_request
    def apply_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Cache-Control"] = "no-store"
        return response

    return app
