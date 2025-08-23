# app.py
import redis, os, uuid, time, logging, json
from flask import Flask, request, jsonify, g, render_template
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
#from extensions import limiter              
from helpers import json_error, log_event 
from config import SQLALCHEMY_DATABASE_URI, SQLALCHEMY_TRACK_MODIFICATIONS
from models import db, User 
# NOTE: Your API endpoints are in api/routes.py; we just register the blueprint below.

# ----------------------------
# Create app + core config
# ----------------------------
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev")
app.config["SQLALCHEMY_DATABASE_URI"] = SQLALCHEMY_DATABASE_URI
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = SQLALCHEMY_TRACK_MODIFICATIONS
app.config["RATELIMIT_HEADERS_ENABLED"] = True
app.config["RATELIMIT_ENABLED"] = True 
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1) 

# ----------------------------
# DB init
# ----------------------------
db.init_app(app)

# ----------------------------
# Rate limiting
# ----------------------------
def rate_limit_key():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    return token or get_remote_address()

limiter = Limiter(                       # create it here
    key_func=rate_limit_key,
    storage_uri=os.environ.get("REDIS_URL", "memory://"),
    default_limits=[],                   # no app-wide default
    headers_enabled=True,                # force headers on
    auto_check=True,                     # ensure checks run
)
limiter.init_app(app) 
#print("APP limiter id:", id(limiter))

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
rds = redis.from_url(REDIS_URL, decode_responses=True)

# ----------------------------
# Register the API blueprint
# ----------------------------
# API blueprint
from api import api as api_bp
limiter.limit("100 per minute")(api_bp)
app.register_blueprint(api_bp, url_prefix="/api")

# UI blueprint
#from ui import ui as ui_bp
#app.register_blueprint(ui_bp)

# ----------------------------
# Request ID + simple logging
# ----------------------------
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("app")

@app.before_request
def _set_req_id_and_timer():
    g.request_id = str(uuid.uuid4())
    g._t0 = time.time()

@app.after_request
def _add_req_id(resp):
    resp.headers["X-Request-ID"] = g.get("request_id", "")
    return resp


# ----------------------------
# UI/home (optional)
# ----------------------------
@app.route("/")
def home():
    # if you have templates/home.html, render it; otherwise return a plain OK
    try:
        return render_template("home.html")
    except Exception:
        return "OK", 200


# ----------------------------
# Create tables (dev convenience)
# ----------------------------
with app.app_context():
    db.create_all()
    # quick console dump to confirm DB wired


# ----------------------------
# Expose helpers to other modules that import from app
# ----------------------------
# (Only if you still import these from routes.py; otherwise you already moved them to helpers.py)
# from helpers import json_error, log_event  # if you keep them in helpers.py, ignore the defs above.
