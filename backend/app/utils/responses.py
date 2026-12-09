from flask import jsonify


def success_response(data=None, meta=None, status_code: int = 200):
    payload = {"success": True, "data": data}
    if meta is not None:
        payload["meta"] = meta
    return jsonify(payload), status_code


def error_response(code: str, message: str, status_code: int = 400, details=None):
    error_body = {
        "code": code,
        "message": message,
    }
    if details is not None:
        error_body["details"] = details
    return jsonify({"success": False, "error": error_body}), status_code
