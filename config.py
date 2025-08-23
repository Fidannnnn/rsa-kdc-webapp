# for db
# config.py

import os

SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or "sqlite:///app.db"
SQLALCHEMY_TRACK_MODIFICATIONS = False

