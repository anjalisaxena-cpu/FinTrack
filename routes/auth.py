import sqlite3

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from extensions import limiter
from models.database import get_db


auth = Blueprint("auth", __name__)


@auth.route("/login", methods=["GET"])
def login_page():
    return render_template("login.html")


@auth.route("/login", methods=["POST"])
@limiter.limit("5 per minute")
def login():
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    user = get_db().execute(
        "SELECT * FROM users WHERE email = ?", (email,)
    ).fetchone()

    if not user or not check_password_hash(user["password_hash"], password):
        flash("Invalid email or password.", "error")
        return redirect(url_for("auth.login_page"))

    session.clear()
    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    return redirect(url_for("dashboard"))


@auth.route("/signup", methods=["GET"])
def signup_page():
    return render_template("signup.html")


@auth.route("/signup", methods=["POST"])
@limiter.limit("5 per minute")
def signup():
    form = request.form
    name = form.get("name", "").strip()
    email = form.get("email", "").strip().lower()
    phone = form.get("phone", "").strip()
    password = form.get("password", "")
    confirm = form.get("confirm", "")
    security_question = form.get("security_question", "").strip()
    security_answer = form.get("security_answer", "").strip().lower()

    if not name or not email or not password or not security_question or not security_answer:
        flash("Please fill all required fields.", "error")
        return redirect(url_for("auth.signup_page"))
    if password != confirm:
        flash("Passwords do not match.", "error")
        return redirect(url_for("auth.signup_page"))
    if len(password) < 8:
        flash("Password must be at least 8 characters.", "error")
        return redirect(url_for("auth.signup_page"))

    db = get_db()
    existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if existing:
        flash("This email is already registered.", "error")
        return redirect(url_for("auth.signup_page"))

    try:
        db.execute(
            """INSERT INTO users
               (name, email, phone, password_hash, security_question, security_answer_hash)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (name, email, phone, generate_password_hash(password), security_question,
             generate_password_hash(security_answer)),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        flash("This email is already registered.", "error")
        return redirect(url_for("auth.signup_page"))
    flash("Account created. Please log in.", "success")
    return redirect(url_for("auth.login_page"))


@auth.get("/logout")
def logout_confirmation():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    return render_template("logout.html")


@auth.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login_page"))


@auth.route("/forgot-password", methods=["GET"])
def forgot_password_page():
    return render_template("forgot.html")


@auth.route("/forgot-password", methods=["POST"])
@limiter.limit("5 per minute")
def forgot_password():
    form = request.form
    email = form.get("email", "").strip().lower()
    answer = form.get("answer", "").strip().lower()
    new_password = form.get("new_password", "")
    confirm_password = form.get("confirm_password", "")
    user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

    if not user or not check_password_hash(user["security_answer_hash"], answer):
        flash("Email or security answer is incorrect.", "error")
    elif len(new_password) < 8 or new_password != confirm_password:
        flash("Use matching passwords with at least 8 characters.", "error")
    else:
        db = get_db()
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                   (generate_password_hash(new_password), user["id"]))
        db.commit()
        flash("Password reset successfully. Please log in.", "success")
        return redirect(url_for("auth.login_page"))
    return redirect(url_for("auth.forgot_password_page"))
