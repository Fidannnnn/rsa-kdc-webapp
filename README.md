# RSA–KDC Web App

> **Developer‑focused README** for your CV/portfolio project. This documents the real code you shared (UI + API + models + ops + templates) and your Render deployment (Postgres + Redis). Security caveats are called out since the crypto is intentionally educational.

---

## Table of Contents
- [Overview](#overview)
- [Features](#features)
- [System Architecture](#system-architecture)
  - [Data model](#data-model)
  - [Runtime flow](#runtime-flow)
  - [Directory structure](#directory-structure)
- [Tech Stack](#tech-stack)
- [Local Development](#local-development)
  - [Prereqs](#prereqs)
  - [Setup](#setup)
  - [Run (SQLite)](#run-sqlite)
  - [Seed & Indexes](#seed--indexes)
- [Production (Render)](#production-render)
  - [Procfile](#procfile)
  - [Environment variables](#environment-variables)
  - [First‑run checklist](#first-run-checklist)
- [API Reference](#api-reference)
  - [Auth](#auth)
  - [Users](#users)
  - [Sessions](#sessions)
  - [Messages](#messages)
  - [Analytics](#analytics)
  - [Tokens](#tokens)
  - [Health/Debug](#healthdebug)
- [Web UI](#web-ui)
- [Security Notes & Limitations](#security-notes--limitations)
- [Troubleshooting](#troubleshooting)
- [Roadmap](#roadmap)
- [License](#license)

---

## Overview
A minimal **Key Distribution Center (KDC)** demo for messaging:
- Users register and get an **RSA** keypair.
- Two users create a **labeled session**; the server generates a small **Caesar** key and stores **RSA‑encrypted** copies for each user.
- The sender uses their private key `d` to decrypt the session key, **Caesar‑encrypts** plaintext, and stores it as a message.
- The receiver uses their `d` to recover the same Caesar key and decrypt received messages.

> ⚠️ **Educational only.** RSA here uses tiny, demo primes (two‑digit) and Caesar is not secure. See [Security Notes](#security-notes--limitations).

## Features
- User registration with generated `(e, n, d)`; server stores only `(e, n)`.
- Create sessions between two users with **encrypted Caesar keys** for both parties.
- Send messages in a session (client supplies `d`; server derives Caesar key and stores ciphertext).
- Read messages by selecting sender + label and providing `d` to derive the Caesar key.
- JSON **API** with bearer **tokens**, simple **rate limiting**, and short‑lived **Redis caching**.
- **Bootstrap UI** (multi‑step wizards) for register / create session / send / read.
- Seeder + indexer scripts for demo/perf testing.

## System Architecture

### Data model
- **User**: `id`, `name` (unique), RSA `e`, `n`.
- **Session**: `id`, `from_user`, `to_user`, `label` (unique combo), `encrypted_for_sender`, `encrypted_for_receiver`.
- **Message**: `id`, `sender`, `receiver`, `session_label`, `encrypted_text` (Caesar ciphertext).
- **ApiToken**: `id`, `token` (hex), `user_name`, `created_at`.

Important indexes:
- Unique: `(from_user, to_user, label)` on `sessions`.
- Filtering: `(receiver, sender, session_label)` on `messages` + several single‑column indexes.

### Runtime flow
1. **/register** → generate RSA keys; persist `(name, e, n)`; show `(e, n, d)` to user once.
2. **/create-session** → generate Caesar key `0..25`; encrypt to both users using RSA → store.
3. **/send-message** (3 steps): provide `username + d` → choose partner + label → server decrypts Caesar key using `d`, Caesar‑encrypts plaintext, stores message.
4. **/read-messages** (4 steps): provide `username` → choose `sender` → choose `label` + provide `d` → server decrypts session key and returns last 100 messages with both encrypted + decrypted.

### Directory structure
```
project-root/
├─ app.py                # Flask app (DB, Redis, limiter, blueprints)
├─ config.py             # DATABASE_URL, Redis URL, etc.
├─ models.py             # User, Session, Message, ApiToken (+ indexes)
├─ helpers.py            # json_error, require_auth, log_event
├─ rsa_utils.py          # demo RSA (two‑digit primes!), encrypt/decrypt
├─ caesar_utils.py       # Caesar cipher (letters only)
├─ requirements.txt
├─ client.py             # legacy example client (not used by /api)
├─ ratetest.py           # limiter sanity test script
├─ api/
│  ├─ __init__.py        # Blueprint('/api') registration
│  └─ routes.py          # Users, Sessions, Messages, Tokens, Analytics, Health
├─ ui/
│  ├─ __init__.py        # Blueprint('ui'), templates dir
│  └─ routes.py          # Register, Create Session, Send, Read
├─ ops/
│  ├─ create_indexes.py  # Adds SQLite indexes (optional)
│  └─ seed_messages.py   # High‑volume seeder (env‑tunable)
└─ templates/
   ├─ base.html          # Bootstrap layout + navbar + flash
   ├─ home.html          # Landing with quick links
   ├─ register.html      # Shows generated keys (e,n,d)
   ├─ create_session.html# Shows encrypted keys
   ├─ send_message.html  # 3‑step wizard; shows Caesar key
   ├─ read_messages.html # 4‑step wizard; shows decrypted text
   └─ request_key.html   # (unused)
```

## Tech Stack
- **Python** 3.11+
- **Flask** 3.x, **Jinja2**, **SQLAlchemy** 2.x
- **PostgreSQL** (Render, production) / **SQLite** (local default)
- **Redis** 5.x (Render) for caching + rate‑limiting backend
- **Flask‑Limiter** (Redis storage)
- **Gunicorn** (Render web dyno)
- **Marshmallow** (request validation)

## Local Development

### Prereqs
- Python 3.11+
- `pip`, `venv`

### Setup
```bash
git clone <your-repo-url>
cd <repo>
python -m venv .venv
# Windows PowerShell
. .venv/Scripts/Activate.ps1
# macOS/Linux
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` (or export in shell) for local use:
```
# local defaults (SQLite/No Redis)
SECRET_KEY=dev-secret
DATABASE_URL=sqlite:///app.db
# Optional if you have Redis locally
REDIS_URL=redis://localhost:6379/0
SEED_TOKEN=dev-seed
```

### Run (SQLite)
```bash
python app.py
# or with Flask dev server (if you prefer)
# flask --app app:app run --debug
```
App listens on `http://127.0.0.1:5000/` by default.

### Seed & Indexes
**(Optional)** Create indexes (mostly relevant for SQLite dev):
```bash
python ops/create_indexes.py
```
Seed demo data (tunable via env):
```bash
# default: 100k messages, 50 users, 2 sessions/pair, batch 5000
python ops/seed_messages.py
# or customize
SEED_MESSAGES_TOTAL=20000 SEED_USERS_TOTAL=20 SESSIONS_PER_PAIR=3 SEED_BATCH=1000 \
python ops/seed_messages.py
```
Counts are printed at the end.

## Production (Render)

### Procfile
```
web: gunicorn -w 3 -k gthread -t 120 -b 0.0.0.0:$PORT app:app
```

### Environment variables
Set these in the Render **Environment** tab:
```
SECRET_KEY=<random-long-secret>
DATABASE_URL=postgresql+psycopg2://<user>:<pass>@<host>:5432/<db>
REDIS_URL=redis://:<password>@<host>:6379/0
SEED_TOKEN=<any-random-string>
# optional limiter tuning (defaults are fine for demo)
```

### First‑run checklist
1. Deploy the web service with the Procfile above.
2. Ensure the managed **Postgres** (DATABASE_URL) and **Redis** (REDIS_URL) are set.
3. Boot once to let `db.create_all()` create tables.
4. (Optional) Hit the admin seeder:
   ```
   curl -X POST https://<your-app>/api/admin/seed \
     -H "X-Seed-Token: $SEED_TOKEN"
   ```
5. Open the UI at `/` and try **Register → Create Session → Send → Read**.

## API Reference
Base URL: `/api`

### Auth
- Bearer tokens via `Authorization: Bearer <token>`.
- Create a token:
  ```bash
  curl -X POST /api/tokens -H 'Content-Type: application/json' -d '{"user":"Alice"}'
  # → { token: "...48-char hex..." }
  ```
- Protected endpoints below are marked **(auth)**.

### Users
- **POST** `/api/users` — create user with generated RSA keys.
  - Req: `{ name: string }`
  - Res: `{ id, name, public: { e, n }, private: { d } }`
  - 409 on duplicate name.
- **GET** `/api/users?name=Alice` — lookup by query.
- **GET** `/api/users/Alice` — lookup by path.

### Sessions
- **POST** `/api/sessions` **(auth)** — create a labeled session between two users.
  - Req: `{ from_user, to_user, label }`
  - Res: `{ encrypted_keys: { [from_user]: int, [to_user]: int } }`
  - Prevents self‑sessions and duplicate `(from_user, to_user, label)`.
- **GET** `/api/sessions?user=Alice&page=1&per=50` — list sessions (pagination).

### Messages
- **POST** `/api/messages` **(auth)** — send a message in a session.
  - Req: `{ sender, receiver, session_label, plaintext, caesar_key? | private_d? }`
    - If `private_d` provided: server decrypts the stored RSA‑wrapped Caesar key for `sender`.
    - Else if `caesar_key` provided: uses it directly.
  - Res: `{ id, sender, receiver, session_label }`
  - Rate limits: moderate per‑minute and per‑hour.
- **GET** `/api/messages?receiver=Bob&sender=Alice&session_label=chat1&page=1&per=50`
  - Res is cached briefly in Redis (returns `X-Cache: HIT|MISS`).

### Analytics
- **GET** `/api/analytics/summary?user=Alice` **(auth)**
  - Returns counts and top senders for the user (short‑term Redis cache; `X-Analytics-Cache`).

### Tokens
- **POST** `/api/tokens` — create a token bound to a user name.
- **GET** `/api/debug/whoami` **(auth)** — echo token’s user.

### Health/Debug
- `GET /api/ping` → `{ ok: true }`
- `GET /api/healthz`, `GET /api/readyz`
- `GET /api/debug/limit` — shows limiter header behavior
- `POST /api/admin/seed` — requires `X-Seed-Token`

## Web UI
Bootstrap UI with a top navbar (`base.html`). Pages:
- **Home** (`/`) — quick links to flows.
- **Register** — generates `(e, n, d)`; stores `(e, n)` only; warns to save `d`.
- **Create Session** — creates session and shows both users’ **RSA‑encrypted Caesar keys**.
- **Send Message** — 3‑step wizard: user enters `d`, picks partner + label, writes plaintext; page shows the decrypted Caesar key for transparency.
- **Read Messages** — 4‑step wizard to select sender + label and decrypt the last 100 messages (shows encrypted + decrypted text).

## Security Notes & Limitations
- **RSA implementation is for learning only**:
  - Uses **two‑digit primes** (`10..99`) and small `e` (starts from `3`), with custom `modinv`. This is **trivially breakable**.
  - Replace with `cryptography`/`PyCryptodome` and **2048+ bit** keys for any non‑demo use.
- **Caesar cipher**: only shifts ASCII letters; non‑letters unchanged; not secure.
- **Server‑side key unwrap**: users submit private `d` to the server to unwrap the Caesar key. This is convenient for a demo but not acceptable for real security. Prefer **client‑side** decryption.

### Hardening ideas (future work)
- Switch RSA to a real library + 2048‑bit keys; or use X25519 + AEAD for session keys.
- Replace Caesar with **AES‑GCM** session encryption.
- Move all key operations to the **client/browser** (WebCrypto) so the server never sees private keys or plaintext.
- Add user accounts + password auth (or OAuth) instead of bare name + token.
- Proper migrations (Alembic) and CI (lint/tests/type checking).

## Troubleshooting
- **Duplicate user**: `POST /api/users` returns 409 → pick a different `name`.
- **“Session already exists”** when creating: The combo `(from_user, to_user, label)` is unique.
- **Auth errors** on POSTs to `/api/sessions` or `/api/messages`: ensure `Authorization: Bearer <token>` header.
- **Redis not connected** (local): disable limiter cache or set `REDIS_URL` to a reachable instance.
- **SQLite performance**: run `ops/create_indexes.py` or switch to Postgres locally.
- **Seeder volume**: tune `SEED_MESSAGES_TOTAL`, `SESSIONS_PER_PAIR`, and `SEED_BATCH` to avoid timeouts.

## Roadmap
- Client‑side crypto with WebCrypto.
- AES‑GCM for message payloads; per‑message IVs + auth tags.
- Message pagination UI and search.
- User key export/import flows.
- Dockerfile + devcontainer.

## License
MIT (or add a different license file if you prefer).

---

### Maintainer
- **Fidan Alizada** — add GitHub/contact link.

