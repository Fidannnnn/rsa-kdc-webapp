from . import api
import json, time, os

from rsa_utils import generate_rsa_keys
from flask import request, jsonify, make_response, current_app
from models import db, User, Session, Message
from rsa_utils import rsa_encrypt, rsa_decrypt
from caesar_utils import caesar_encrypt, caesar_decrypt
from marshmallow import ValidationError
from schemas.users import CreateUserSchema
from schemas.sessions import CreateSessionSchema
from schemas.messages import PostMessageSchema
from helpers import json_error, require_auth, log_event
from app import limiter, rds
from sqlalchemy import func

#print("ROUTES limiter id:", id(limiter))


@api.get("/ping")
@limiter.exempt
def ping():
    return {"ok": True}, 200

@api.get("/debug/limit")
@limiter.limit("1 per minute", override_defaults=True)
def debug_limit():
    return {"note": "1/min; second back-to-back call should 429"}, 200

@api.route("/__limitprobe", methods=["GET", "POST"])
@limiter.limit("2 per minute")
def limit_probe():
    return {"ok": True}, 200 


@api.route("/users", methods=["POST"])
@limiter.limit("5 per minute") 
def create_user():
    """
    Create a new user
    ---
    tags:
      - Users
    consumes:
      - application/json
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required:
            - name
          properties:
            name:
              type: string
              description: The name of the user
              example: Alice
    responses:
      201:
        description: User successfully created
        schema:
          type: object
          properties:
            id:
              type: integer
            name:
              type: string
            public:
              type: object
              properties:
                e:
                  type: string
                n:
                  type: string
            private:
              type: object
              properties:
                d:
                  type: string
      400:
        description: Name is missing
      409:
        description: User already exists
    """
    try:
        payload = CreateUserSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return json_error("validation_error", str(err.messages), 400)

    name = payload["name"].strip()
    if User.query.filter_by(name=name).first():
        return json_error("conflict", "user already exists", 409)

    keys = generate_rsa_keys()
    u = User(name=name, e=keys["e"], n=keys["n"])
    db.session.add(u); db.session.commit()
    log_event("user_created", user=u.name, user_id=u.id)
    return jsonify({
        "id": u.id,
        "name": u.name,
        "public": {"e": u.e, "n": u.n},
        "private": {"d": keys["d"]}
    }), 201





@api.get("/users")
def get_user():
    """
    Get a user by name
    ---
    tags:
      - Users
    parameters:
      - in: query
        name: name
        type: string
        required: true
        description: Username to look up
        example: Alice
    responses:
      200:
        description: Found
        schema:
          type: object
          properties:
            id: { type: integer }
            name: { type: string }
            public:
              type: object
              properties:
                e: { type: string, description: "RSA public exponent" }
                n: { type: string, description: "RSA modulus" }
      400:
        description: Missing name
      404:
        description: Not found
    """
    name = (request.args.get("name") or "").strip()
    if not name:
        return json_error("bad_request", "name is required")
    u = User.query.filter_by(name=name).first()
    if not u:
        return json_error("not_found", "user not found", 404)
    return jsonify({
        "id": u.id,
        "name": u.name,
        "public": {"e": u.e, "n": u.n}
    }), 200

@api.get("/users/<name>")
def get_user_by_path(name):
    """
    Get a user by name (path param)
    ---
    tags:
      - Users
    parameters:
      - in: path
        name: name
        type: string
        required: true
        example: Alice
    responses:
      200:
        description: Found
        schema:
          type: object
          properties:
            id: { type: integer }
            name: { type: string }
            public:
              type: object
              properties:
                e: { type: string }
                n: { type: string }
    """
    name = (name or "").strip()
    if not name:
        return json_error("bad_request", "name is required")
    u = User.query.filter_by(name=name).first()
    if not u:
        return json_error("not_found", "user not found", 404)
    return jsonify({"id": u.id, "name": u.name, "public": {"e": u.e, "n": u.n}}), 200

@api.route("/sessions", methods=["POST"])
@limiter.limit("10 per minute")
def create_session_api():
    """
    Create a session between two users
    ---
    tags:
      - Sessions
    consumes:
      - application/json
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required: [from_user, to_user, label]
          properties:
            from_user: { type: string, example: Alice }
            to_user:   { type: string, example: Bob }
            label:     { type: string, example: chat1 }
    responses:
      201:
        description: Session created; Caesar key encrypted to each participant
      404:
        description: sender or receiver not found
      409:
        description: session with this label already exists
    """
    tok = require_auth()
    if not tok:
        return json_error("unauthorized", "missing or invalid bearer token", 401)
    try:
        payload = CreateSessionSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return json_error("validation_error", str(err.messages), 400)

    from_user = payload["from_user"].strip()
    to_user   = payload["to_user"].strip()
    label     = payload["label"].strip()

    if from_user == to_user:
        return json_error("invalid", "cannot create a session with yourself")

    if from_user == to_user:
        return json_error("invalid", "cannot create a session with yourself")

    sender = User.query.filter_by(name=from_user).first()
    receiver = User.query.filter_by(name=to_user).first()
    if not sender or not receiver:
        return json_error("not_found", "sender or receiver not found", 404)

    # directional duplicate check (same as your UI)
    existing = Session.query.filter_by(from_user=from_user, to_user=to_user, label=label).first()
    if existing:
        return json_error("conflict", "session with this label already exists", 409)

    import random
    session_key = random.randint(0, 25)

    enc_for_sender   = rsa_encrypt(session_key, sender.e, sender.n)
    enc_for_receiver = rsa_encrypt(session_key, receiver.e, receiver.n)

    s = Session(
        from_user=from_user,
        to_user=to_user,
        label=label,
        encrypted_for_sender=enc_for_sender,
        encrypted_for_receiver=enc_for_receiver,
    )
    db.session.add(s)
    db.session.commit()
    log_event("session_created", session_id=s.id, from_user=s.from_user, to_user=s.to_user, label=s.label)
    return jsonify({
        "id": s.id,
        "from_user": s.from_user,
        "to_user": s.to_user,
        "label": s.label,
        "encrypted_keys": { from_user: enc_for_sender, to_user: enc_for_receiver }
    }), 201
    



@api.get("/sessions")
def list_sessions():
    """
    List sessions (optionally for a specific user)
    ---
    tags:
      - Sessions
    parameters:
      - in: query
        name: user
        type: string
        required: false
        description: Return sessions where this user participates
      - in: query
        name: page
        type: integer
        default: 1
      - in: query
        name: per
        type: integer
        default: 25
    responses:
      200:
        description: Paginated list of sessions
    """
    user = (request.args.get("user") or "").strip()
    page = max(1, int(request.args.get("page", 1)))
    per  = min(100, max(1, int(request.args.get("per", 25))))

    q = Session.query
    if user:
        q = q.filter((Session.from_user == user) | (Session.to_user == user))

    items = q.order_by(Session.id.desc()).paginate(page=page, per_page=per, error_out=False)

    return jsonify({
        "page": page,
        "per": per,
        "total": items.total,
        "data": [
            {"id": s.id, "from_user": s.from_user, "to_user": s.to_user, "label": s.label}
            for s in items.items
        ]
    }), 200

@api.route("/messages", methods=["POST"])
@limiter.limit("40 per minute; 1000 per hour") 
def post_message():
    """
    Send a message in a session
    ---
    tags:
      - Messages
    consumes:
      - application/json
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required: [sender, receiver, session_label, plaintext]
          properties:
            sender:         { type: string, example: Alice }
            receiver:       { type: string, example: Bob }
            session_label:  { type: string, example: chat1 }
            plaintext:      { type: string, example: "hello bob" }
            caesar_key:
              type: integer
              description: Optional if private_d provided
            private_d:
              type: integer
              description: Optional; if provided we derive caesar_key by RSA using sender's modulus
    responses:
      201:
        description: Message stored (encrypted with Caesar)
        schema:
          type: object
          properties:
            id:             { type: integer }
            encrypted_text: { type: string }
      400:
        description: validation or decrypt error
      404:
        description: session or sender user not found
    """
    tok = require_auth()
    if not tok:
        return json_error("unauthorized", "missing or invalid bearer token", 401)
    try:
        payload = PostMessageSchema().load(request.get_json(silent=True) or {})
    except ValidationError as err:
        return json_error("validation_error", str(err.messages), 400)

    sender    = payload["sender"].strip()
    receiver  = payload["receiver"].strip()
    label     = payload["session_label"].strip()
    plaintext = payload["plaintext"]

    # Enforce “either caesar_key OR private_d”
    caesar_key = payload.get("caesar_key")
    private_d  = payload.get("private_d")
    if caesar_key is None and private_d is None:
        return json_error("bad_request", "provide caesar_key OR private_d", 400)
    
    # find the session (either direction, same label)
    sess = Session.query.filter_by(label=label).filter(
        ((Session.from_user == sender) & (Session.to_user == receiver)) |
        ((Session.from_user == receiver) & (Session.to_user == sender))
    ).first()
    if not sess:
        return json_error("not_found", "session not found", 404)

    # Obtain Caesar key
    ck = payload.get("caesar_key")
    if ck is None:
        private_d = payload.get("private_d")
        if private_d is None:
            return json_error("bad_request", "provide caesar_key OR private_d to derive it")
        try:
            private_d = int(private_d)
        except Exception:
            return json_error("bad_request", "private_d must be integer")

        # choose correct encrypted key for the SENDER
        enc_key = sess.encrypted_for_sender if sess.from_user == sender else sess.encrypted_for_receiver

        # need sender's modulus n to RSA-decrypt
        u = User.query.filter_by(name=sender).first()
        if not u:
            return json_error("not_found", "sender user record not found", 404)

        try:
            ck = rsa_decrypt(enc_key, private_d, u.n)
        except Exception as e:
            return json_error("decrypt_error", f"failed to decrypt caesar key: {e}", 400)

    # Caesar-encrypt and store
    ciphertext = caesar_encrypt(plaintext, int(ck))
    m = Message(sender=sender, receiver=receiver, session_label=label, encrypted_text=ciphertext)
    db.session.add(m)
    db.session.commit()
    try:
        for p in range(1, 4):  # pages 1..3
            # exact sender filter
            rds.delete(f"msgs:{receiver}:{sender}:{label}:{p}:25")
            # “any sender” for same receiver+label
            rds.delete(f"msgs:{receiver}::{label}:{p}:25")
            # just receiver (broad)
            rds.delete(f"msgs:{receiver}::::{p}:25")
        log_event("cache_invalidate", receiver=receiver, sender=sender, label=label)
    except Exception as e:
        log_event("cache_invalidate_error", error=str(e))
    return jsonify({"id": m.id, "encrypted_text": ciphertext}), 201


@api.get("/messages")
def list_messages():
    """
    List messages (filterable)
    ---
    tags:
      - Messages
    parameters:
      - in: query
        name: receiver
        type: string
      - in: query
        name: sender
        type: string
      - in: query
        name: session_label
        type: string
      - in: query
        name: page
        type: integer
        default: 1
      - in: query
        name: per
        type: integer
        default: 25
    responses:
      200:
        description: Paginated messages
        schema:
          type: object
          properties:
            page:  { type: integer }
            per:   { type: integer }
            total: { type: integer }
            data:
              type: array
              items:
                type: object
                properties:
                  id:            { type: integer }
                  sender:        { type: string }
                  receiver:      { type: string }
                  session_label: { type: string }
                  encrypted_text:{ type: string }
    """
    receiver = (request.args.get("receiver") or "").strip()
    sender   = (request.args.get("sender") or "").strip()
    label    = (request.args.get("session_label") or "").strip()
    page = max(1, int(request.args.get("page", 1)))
    per  = min(100, max(1, int(request.args.get("per", 25))))

    key = f"msgs:{receiver}:{sender}:{label}:{page}:{per}"

    # -------- TRY CACHE --------
    try:
        cached = rds.get(key)
    except Exception as e:
        cached = None
        log_event("cache_error_get", key=key, error=str(e))

    if cached:
        try:
            payload = json.loads(cached)
            log_event("cache_hit", key=key)
            resp = make_response(jsonify(payload), 200)
            resp.headers["X-Cache"] = "HIT"
            return resp
        except Exception as e:
            log_event("cache_error_decode", key=key, error=str(e))

    # -------- DB QUERY (cold) --------
    t0 = time.time()
    q = Message.query
    if receiver: q = q.filter_by(receiver=receiver)
    if sender:   q = q.filter_by(sender=sender)
    if label:    q = q.filter_by(session_label=label)

    items = q.order_by(Message.id.desc()).paginate(page=page, per_page=per, error_out=False)

    payload = {
        "page": page, "per": per, "total": items.total,
        "data": [
            {"id": m.id, "sender": m.sender, "receiver": m.receiver,
             "session_label": m.session_label, "encrypted_text": m.encrypted_text}
            for m in items.items
        ]
    }

    # cache it
    try:
        rds.setex(key, 30, json.dumps(payload))
        log_event("cache_miss_set", key=key, db_ms=int((time.time()-t0)*1000))
    except Exception as e:
        log_event("cache_error_set", key=key, error=str(e))

    resp = make_response(jsonify(payload), 200)
    resp.headers["X-Cache"] = "MISS"
    resp.headers["X-DB-Ms"] = str(int((time.time()-t0)*1000))
    return resp
    

import secrets
from models import ApiToken

@api.post("/tokens")
def create_token():
    """
    Create an API token for a user
    ---
    tags: [Auth]
    consumes: [application/json]
    parameters:
      - in: body
        name: body
        required: true
        schema:
          type: object
          required: [user]
          properties:
            user: {type: string, example: Alice}
    responses:
      201: {description: Created}
      404: {description: User not found}
    """
    data = request.get_json(silent=True) or {}
    user = (data.get("user") or "").strip()
    if not user:
        return json_error("bad_request", "user required")
    if not User.query.filter_by(name=user).first():
        return json_error("not_found", "user not found", 404)
    tok = secrets.token_hex(24)  # 48 chars
    rec = ApiToken(user_name=user, token=tok)
    db.session.add(rec); db.session.commit()
    return jsonify({"user": user, "token": tok}), 201


@api.get("/analytics/summary")
def analytics_summary():
    """
    Summary stats for a user
    ---
    tags: [Analytics]
    parameters:
      - in: query
        name: user
        type: string
        required: true
    responses:
      200: { description: OK }
    """

    user = (request.args.get("user") or "").strip()
    if not user:
        return json_error("bad_request", "user required")

    key = f"analytics:{user}"

    # try cache first
    try:
        cached = rds.get(key)
    except Exception as e:
        cached = None
        log_event("analytics_cache_error_get", user=user, error=str(e))

    if cached:
        try:
            payload = json.loads(cached)
            log_event("analytics_cache_hit", user=user)
            resp = jsonify(payload)
            resp.headers["X-Analytics-Cache"] = "HIT"
            return resp, 200
        except Exception as e:
            log_event("analytics_cache_error_decode", user=user, error=str(e))

    # compute fresh
    t0 = time.time()
    total_received = Message.query.filter_by(receiver=user).count()
    total_sent = Message.query.filter_by(sender=user).count()
    sessions_count = Session.query.filter(
        (Session.from_user == user) | (Session.to_user == user)
    ).count()

    top = (
        db.session.query(Message.sender, func.count(Message.id).label("cnt"))
        .filter_by(receiver=user)
        .group_by(Message.sender)
        .order_by(func.count(Message.id).desc())
        .limit(5)
        .all()
    )
    top_senders = [{"sender": s, "count": c} for (s, c) in top]

    payload = {
        "user": user,
        "total_received": total_received,
        "total_sent": total_sent,
        "sessions_count": sessions_count,
        "top_senders": top_senders,
        "latency_ms": int((time.time() - t0) * 1000)
    }

    # save to cache (TTL 15s)
    try:
        rds.setex(key, 15, json.dumps(payload))
        log_event("analytics_cache_miss", user=user)
    except Exception as e:
        log_event("analytics_cache_error_set", user=user, error=str(e))

    resp = jsonify(payload)
    resp.headers["X-Analytics-Cache"] = "MISS"
    return resp, 200


@api.get("/healthz")
@limiter.exempt
def healthz():
    return jsonify({"ok": True}), 200

@api.get("/readyz")
@limiter.exempt
def readyz():
    try:
        db.session.execute(db.text("SELECT 1"))
        return jsonify({"ready": True}), 200
    except Exception as e:
        return jsonify({"ready": False, "error": str(e)}), 503
    
@api.get("/debug/whoami")
def debug_whoami():
    tok = require_auth()
    if not tok:
        return json_error("unauthorized", "missing or invalid bearer token", 401)
    return jsonify({"user": tok.user_name}), 200

@api.post("/admin/seed")
def admin_seed():
    # very simple guard
    if request.headers.get("X-Seed-Token") != os.environ.get("SEED_TOKEN"):
        return jsonify({"error": "forbidden"}), 403

    # Parse optional JSON body or query params
    # defaults kept small to avoid long blocking requests
    params = request.get_json(silent=True) or {}
    total_messages   = int(params.get("total_messages")   or request.args.get("total_messages")   or 200)
    total_users      = int(params.get("total_users")      or request.args.get("total_users")      or 10)
    sessions_per     = int(params.get("sessions_per_pair")or request.args.get("sessions_per_pair")or 2)
    batch_size       = int(params.get("batch_size")       or request.args.get("batch_size")       or 1000)

    try:
        # Import here so normal app startup doesn't import seeder every time
        from ops import seed_messages as sm

        # If seeder expects to manage app_context itself, great.
        # If not, this also works safely:
        with current_app.app_context():
            if hasattr(sm, "run"):
                sm.run(
                    total_messages=total_messages,
                    total_users=total_users,
                    sessions_per_pair=sessions_per,
                    batch_size=batch_size,
                )
            else:
                return jsonify({"error":"seed_messages.run() not found"}), 500

        # quick counts to return
        from models import User, Session, Message, db
        users = db.session.query(User).count()
        sessions = db.session.query(Session).count()
        messages = db.session.query(Message).count()

        return jsonify({
            "ok": True,
            "params": {
                "total_messages": total_messages,
                "total_users": total_users,
                "sessions_per_pair": sessions_per,
                "batch_size": batch_size
            },
            "counts": {"users": users, "sessions": sessions, "messages": messages}
        }), 201

    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500