# helpers.py
from flask import request, jsonify, g
from models import ApiToken
import logging, json, time

logger = logging.getLogger("app")

def require_auth():
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth.split(" ", 1)[1].strip()
    return ApiToken.query.filter_by(token=token).first()

def json_error(code: str, message: str, http: int = 400):
    return jsonify({
        "error": {
            "code": code,
            "message": message,
            "request_id": getattr(g, "request_id", None)
        }
    }), http

def log_event(event, **fields):
    # lightweight logger; works locally
    fields["event"] = event
    fields["request_id"] = getattr(g, "request_id", None)
    try:
        logger.info(json.dumps(fields))
    except Exception:
        logger.info(f"{event} {fields}")
