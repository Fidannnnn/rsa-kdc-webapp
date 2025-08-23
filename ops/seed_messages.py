# ops/seed_messages.py
# Seeds users, sessions, and a large number of messages for perf testing.

import os, sys, time, random, string
from typing import List, Tuple
from sqlalchemy.exc import IntegrityError

# Make sure we can 'from app import app' when running as a script
PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)

from app import app  # uses your configured DB (SQLite locally, Postgres in prod)
from models import db, User, Session, Message
from rsa_utils import generate_rsa_keys, rsa_encrypt

def randword(n: int = 30) -> str:
    letters = string.ascii_lowercase + "     "  # a few spaces to look like text
    return "".join(random.choice(letters) for _ in range(n)).strip()

def ensure_user(name: str) -> User:
    u = User.query.filter_by(name=name).first()
    if u: return u
    keys = generate_rsa_keys()
    u = User(name=name, e=keys["e"], n=keys["n"])
    db.session.add(u)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        u = User.query.filter_by(name=name).first()
    return u

def ensure_session(a: str, b: str, label: str) -> Session:
    s = Session.query.filter_by(from_user=a, to_user=b, label=label).first()
    if s:
        return s
    au = User.query.filter_by(name=a).first()
    bu = User.query.filter_by(name=b).first()
    # simple Caesar key (0-25), then RSA-encrypt to both
    k = random.randint(0, 25)
    s = Session(
        from_user=a,
        to_user=b,
        label=label,
        encrypted_for_sender=rsa_encrypt(k, au.e, au.n),
        encrypted_for_receiver=rsa_encrypt(k, bu.e, bu.n),
    )
    db.session.add(s)
    db.session.commit()
    return s

def build_pairs(names: List[str]) -> List[Tuple[str, str]]:
    # Directed pairs (user i -> user i+1..i+4) to simulate conversations
    pairs = []
    N = len(names)
    for i in range(N):
        for j in range(1, 5):
            pairs.append((names[i], names[(i + j) % N]))
    return pairs

def run(total_messages: int = 100_000, total_users: int = 50, sessions_per_pair: int = 2, batch_size: int = 5_000):
    random.seed(42)
    print(f"[seed] users={total_users} total_messages={total_messages} sessions_per_pair={sessions_per_pair} batch={batch_size}")

    # 1) Ensure users
    names = [f"user{i}" for i in range(total_users)]
    for n in names:
        ensure_user(n)

    # 2) Ensure sessions for pairs + labels
    pairs = build_pairs(names)  # e.g., (user0->user1), (user0->user2), ...
    labels = [f"chat{j}" for j in range(1, sessions_per_pair + 1)]
    print(f"[seed] creating sessions for {len(pairs)} pairs * {len(labels)} labels ...")
    for a, b in pairs:
        for lab in labels:
            ensure_session(a, b, lab)
    db.session.commit()

    # 3) Bulk insert messages
    print(f"[seed] inserting messages ...")
    t0 = time.time()
    batch: List[Message] = []
    for i in range(1, total_messages + 1):
        a, b = random.choice(pairs)
        lab = random.choice(labels)
        batch.append(Message(sender=a, receiver=b, session_label=lab, encrypted_text=randword()))
        if len(batch) >= batch_size:
            db.session.bulk_save_objects(batch)
            db.session.commit()
            batch.clear()
            if i % (batch_size * 4) == 0:
                elapsed = time.time() - t0
                print(f"[seed] {i}/{total_messages} in {elapsed:.1f}s")

    if batch:
        db.session.bulk_save_objects(batch)
        db.session.commit()

    print(f"[seed] DONE: {total_messages} messages in {time.time() - t0:.1f}s")

if __name__ == "__main__":
    # allow overrides via env if you want:
    total_messages  = int(os.environ.get("SEED_MESSAGES_TOTAL", "100000"))
    total_users     = int(os.environ.get("SEED_USERS_TOTAL", "50"))
    sessions_per    = int(os.environ.get("SESSIONS_PER_PAIR", "2"))
    batch_size      = int(os.environ.get("SEED_BATCH", "5000"))

    with app.app_context():
        run(total_messages=total_messages, total_users=total_users, sessions_per_pair=sessions_per, batch_size=batch_size)

    # quick counts
    with app.app_context():
        print("[seed] counts:",
              "users=", User.query.count(),
              "sessions=", Session.query.count(),
              "messages=", Message.query.count())
