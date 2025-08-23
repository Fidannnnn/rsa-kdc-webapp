from flask import render_template, request, redirect, url_for, flash
from . import ui
from models import db, User, Session, Message
from rsa_utils import generate_rsa_keys, rsa_decrypt, rsa_encrypt
from caesar_utils import caesar_encrypt, caesar_decrypt
from sqlalchemy import or_

@ui.get("/")
def home_page():
    return render_template("home.html")

@ui.route("/register", methods=["GET","POST"])
def register_page():
    if request.method == "GET":
        return render_template("register.html")
    name = (request.form.get("name") or "").strip()
    if not name:
        flash("Name required"); return redirect(url_for("ui.register_page"))
    if User.query.filter_by(name=name).first():
        flash("User exists"); return redirect(url_for("ui.register_page"))
    keys = generate_rsa_keys()
    u = User(name=name, e=keys["e"], n=keys["n"])
    db.session.add(u); db.session.commit()
    return render_template("register.html", generated=True, e=u.e, n=u.n, d=keys["d"])

@ui.route("/create-session", methods=["GET","POST"])
def create_session_page():
    if request.method == "GET":
        return render_template("create_session.html")
    a = (request.form.get("from_user") or "").strip()
    b = (request.form.get("to_user") or "").strip()
    label = (request.form.get("session_label") or "").strip()
    if not a or not b or not label:
        flash("All fields required"); return redirect(url_for("ui.create_session_page"))
    if a == b:
        flash("Cannot create session with yourself"); return redirect(url_for("ui.create_session_page"))
    ua = User.query.filter_by(name=a).first()
    ub = User.query.filter_by(name=b).first()
    if not ua or not ub:
        flash("Users not found"); return redirect(url_for("ui.create_session_page"))
    if Session.query.filter_by(from_user=a,to_user=b,label=label).first():
        flash("Session already exists"); return redirect(url_for("ui.create_session_page"))
    import random
    ck = random.randint(0,25)
    s = Session(from_user=a,to_user=b,label=label,
                encrypted_for_sender=rsa_encrypt(ck, ua.e, ua.n),
                encrypted_for_receiver=rsa_encrypt(ck, ub.e, ub.n))
    db.session.add(s); db.session.commit()
    return render_template("create_session.html",
                           from_user=a, to_user=b,
                           encrypted_keys={a: s.encrypted_for_sender, b: s.encrypted_for_receiver})

@ui.route("/send-message", methods=["GET","POST"])
def send_message_page():
    if request.method == "GET":
        return render_template("send_message.html", step=1)

    username = (request.form.get("username") or "").strip()
    d_str    = (request.form.get("d") or "").strip()
    target   = (request.form.get("target_user") or "").strip()
    label    = (request.form.get("session_label") or "").strip()
    plaintext= request.form.get("plaintext")

    if username and d_str and not target:
        partners = set()
        for s in Session.query.filter(or_(Session.from_user==username, Session.to_user==username)).all():
            partners.add(s.to_user if s.from_user==username else s.from_user)
        labels = sorted({s.label for s in Session.query.filter(or_(Session.from_user==username, Session.to_user==username)).all()})
        return render_template("send_message.html", step=2,
                               username=username, d=d_str,
                               users=sorted(partners), session_labels=labels)

    if username and d_str and target and label and plaintext is None:
        sess = Session.query.filter_by(label=label).filter(
            or_((Session.from_user==username) & (Session.to_user==target),
                (Session.from_user==target) & (Session.to_user==username))
        ).first()
        if not sess:
            flash("Session not found"); return redirect(url_for("ui.send_message_page"))
        u = User.query.filter_by(name=username).first()
        enc_key = sess.encrypted_for_sender if sess.from_user==username else sess.encrypted_for_receiver
        try:
            ck = rsa_decrypt(enc_key, int(d_str), u.n)
        except Exception:
            flash("Bad private d"); return redirect(url_for("ui.send_message_page"))
        return render_template("send_message.html", step=3,
                               username=username, d=d_str,
                               target_user=target, session_label=label,
                               caesar_key=ck)

    if username and d_str and target and label and plaintext is not None:
        sess = Session.query.filter_by(label=label).filter(
            or_((Session.from_user==username) & (Session.to_user==target),
                (Session.from_user==target) & (Session.to_user==username))
        ).first()
        if not sess:
            flash("Session not found"); return redirect(url_for("ui.send_message_page"))
        u = User.query.filter_by(name=username).first()
        enc_key = sess.encrypted_for_sender if sess.from_user==username else sess.encrypted_for_receiver
        ck = rsa_decrypt(enc_key, int(d_str), u.n)
        m = Message(sender=username, receiver=target, session_label=label,
                    encrypted_text=caesar_encrypt(plaintext, int(ck)))
        db.session.add(m); db.session.commit()
        flash("Message sent!")
        return redirect(url_for("ui.send_message_page"))

    return render_template("send_message.html", step=1)

@ui.route("/read-messages", methods=["GET","POST"])
def read_messages_page():
    if request.method == "GET":
        return render_template("read_messages.html", step=1)

    username = (request.form.get("username") or "").strip()
    from_user= (request.form.get("from_user") or "").strip()
    label    = (request.form.get("session_label") or "").strip()
    d_str    = (request.form.get("d") or "").strip()

    if username and not from_user:
        senders = [r[0] for r in db.session.query(Message.sender).filter_by(receiver=username).distinct().all()]
        return render_template("read_messages.html", step=2, username=username, senders=sorted(senders))

    if username and from_user and not label:
        labels = [r[0] for r in db.session.query(Message.session_label).filter_by(receiver=username, sender=from_user).distinct().all()]
        return render_template("read_messages.html", step=3, username=username, from_user=from_user, session_labels=sorted(labels))

    if username and from_user and label and d_str:
        sess = Session.query.filter_by(label=label).filter(
            or_((Session.from_user==username) & (Session.to_user==from_user),
                (Session.from_user==from_user) & (Session.to_user==username))
        ).first()
        if not sess:
            flash("Session not found"); return redirect(url_for("ui.read_messages_page"))
        u = User.query.filter_by(name=username).first()
        enc_key = sess.encrypted_for_sender if sess.from_user==username else sess.encrypted_for_receiver
        ck = rsa_decrypt(enc_key, int(d_str), u.n)
        msgs = Message.query.filter_by(receiver=username, sender=from_user, session_label=label).order_by(Message.id.desc()).limit(100).all()
        messages_list = [{"encrypted": m.encrypted_text, "decrypted": caesar_decrypt(m.encrypted_text, int(ck))} for m in msgs]
        return render_template("read_messages.html", step=4, username=username, from_user=from_user, session_label=label, messages_list=messages_list)

    return render_template("read_messages.html", step=1)
