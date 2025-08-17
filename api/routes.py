from . import api

from flask import request, jsonify
from models import db, User
from rsa_utils import generate_rsa_keys
from app import json_error

@api.post("/users")
def create_user():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return json_error("bad_request", "name is required")
    # unique check
    if User.query.filter_by(name=name).first():
        return json_error("conflict", "user already exists", 409)

    keys = generate_rsa_keys()
    u = User(name=name, e=keys["e"], n=keys["n"])
    db.session.add(u); db.session.commit()

    # return public + one-time private key
    return jsonify({
        "id": u.id,
        "name": u.name,
        "public": {"e": u.e, "n": u.n},
        "private": {"d": keys["d"]}
    }), 201

