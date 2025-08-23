# ratetest.py
from flask import Flask
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

app = Flask(__name__)
app.config["RATELIMIT_HEADERS_ENABLED"] = True

limiter = Limiter(key_func=get_remote_address)
limiter.init_app(app)

@app.get("/ok")
@limiter.limit("2 per minute")
def ok():
    return {"ok": True}, 200

if __name__ == "__main__":
    app.run()
