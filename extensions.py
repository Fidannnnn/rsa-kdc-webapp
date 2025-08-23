# extensions.py
from flask_limiter import Limiter

# we'll finish wiring this in app.py
limiter = Limiter(key_func=lambda: None)
