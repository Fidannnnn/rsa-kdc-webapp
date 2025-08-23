from sqlalchemy import Index, UniqueConstraint
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class User(db.Model):
    __tablename__ = 'users'
    id   = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)  # unique already implies an index in most DBs
    e    = db.Column(db.BigInteger, nullable=False)
    n    = db.Column(db.BigInteger, nullable=False)

class Message(db.Model):
    __tablename__ = 'messages'
    id            = db.Column(db.Integer, primary_key=True)
    sender        = db.Column(db.String(50),  nullable=False, index=True)   # add single-column index
    receiver      = db.Column(db.String(50),  nullable=False, index=True)   # add single-column index
    session_label = db.Column(db.String(100), nullable=False, index=True)   # add single-column index
    encrypted_text= db.Column(db.Text, nullable=False)
    # (Optional) created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)

class Session(db.Model):
    __tablename__ = 'sessions'
    id        = db.Column(db.Integer, primary_key=True)
    from_user = db.Column(db.String(50),  nullable=False, index=True)  # single-column index
    to_user   = db.Column(db.String(50),  nullable=False, index=True)  # single-column index
    label     = db.Column(db.String(100), nullable=False, index=True)  # single-column index
    encrypted_for_sender   = db.Column(db.BigInteger, nullable=False)
    encrypted_for_receiver = db.Column(db.BigInteger, nullable=False)

    __table_args__ = (
        UniqueConstraint('from_user', 'to_user', 'label', name='uq_session_pair_label'),
    )

class ApiToken(db.Model):
    __tablename__ = "api_tokens"
    id         = db.Column(db.Integer, primary_key=True)
    user_name  = db.Column(db.String(50), nullable=False, index=True)
    token      = db.Column(db.String(64), unique=True, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

# Composite indexes (keep these)
Index('ix_messages_receiver_sender_label', Message.receiver, Message.sender, Message.session_label)
Index('ix_sessions_pair_label', Session.from_user, Session.to_user, Session.label)
