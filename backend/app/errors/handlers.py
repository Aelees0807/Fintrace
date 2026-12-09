import logging
from werkzeug.exceptions import HTTPException
from flask_limiter.errors import RateLimitExceeded
from app.utils.responses import error_response

logger = logging.getLogger("fintrace.errors")


def register_error_handlers(app) -> None:
    @app.errorhandler(RateLimitExceeded)
    def handle_rate_limit(_err):
        return error_response(
            code="RATE_LIMIT_EXCEEDED",
            message="Too many requests. Please wait before trying again.",
            status_code=429,
        )

    @app.errorhandler(400)
    def handle_bad_request(err):
        msg = getattr(err, "description", None) or "Invalid request payload."
        return error_response(code="BAD_REQUEST", message=msg, status_code=400)

    @app.errorhandler(404)
    def handle_not_found(_err):
        return error_response(code="NOT_FOUND", message="Requested endpoint was not found.", status_code=404)

    @app.errorhandler(405)
    def handle_method_not_allowed(_err):
        return error_response(code="METHOD_NOT_ALLOWED", message="HTTP method not allowed.", status_code=405)

    @app.errorhandler(HTTPException)
    def handle_http_exception(err):
        return error_response(
            code=err.name.upper().replace(" ", "_"),
            message=err.description or "Request error.",
            status_code=err.code or 400,
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(err):
        # Log exception type cleanly without leaking secrets or exposing tracebacks to clients
        logger.exception("Unhandled server exception: %s", type(err).__name__)
        return error_response(
            code="INTERNAL_ERROR",
            message="An unexpected server error occurred.",
            status_code=500,
        )
