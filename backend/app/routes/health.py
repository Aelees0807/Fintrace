from datetime import datetime, timezone
from flask import Blueprint, current_app
from app.extensions import limiter
from app.utils.responses import success_response

health_bp = Blueprint("health", __name__)


@health_bp.get("/api/health")
@limiter.exempt
def health_check():
    return success_response(
        data={
            "status": "ok",
            "service": "fintrace-api",
            "environment": current_app.config.get("ENVIRONMENT", "development"),
            "supabase_configured": bool(
                current_app.config.get("SUPABASE_URL")
                and current_app.config.get("SUPABASE_ANON_KEY")
            ),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )
