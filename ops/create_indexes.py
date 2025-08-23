from app import app, db
from sqlalchemy import text

with app.app_context():
    db.session.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS uq_session_pair_label ON sessions (from_user, to_user, label);'))
    db.session.execute(text('CREATE INDEX IF NOT EXISTS ix_sessions_pair_label ON sessions (from_user, to_user, label);'))
    db.session.execute(text('CREATE INDEX IF NOT EXISTS ix_messages_receiver_sender_label ON messages (receiver, sender, session_label);'))
    db.session.execute(text('CREATE INDEX IF NOT EXISTS ix_messages_session_label ON messages (session_label);'))
    db.session.execute(text('CREATE INDEX IF NOT EXISTS ix_messages_sender ON messages (sender);'))
    db.session.execute(text('CREATE INDEX IF NOT EXISTS ix_messages_receiver ON messages (receiver);'))
    db.session.execute(text('CREATE INDEX IF NOT EXISTS ix_sessions_from_user ON sessions (from_user);'))
    db.session.execute(text('CREATE INDEX IF NOT EXISTS ix_sessions_to_user ON sessions (to_user);'))
    db.session.execute(text('CREATE INDEX IF NOT EXISTS ix_sessions_label ON sessions (label);'))
    db.session.commit()
    print('Indexes created (SQLite).')
