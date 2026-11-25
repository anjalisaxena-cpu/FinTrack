import base64
import hashlib
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from cryptography.fernet import Fernet, InvalidToken
from flask import Blueprint, current_app, flash, redirect, request, session, url_for

from models.database import get_db
from upstox_feed import feed_status, start_feed


upstox = Blueprint("upstox", __name__)


def get_user_token(user_id):
    row = get_db().execute(
        "SELECT access_token_encrypted, expires_at FROM provider_tokens "
        "WHERE user_id = ? AND provider = 'upstox'",
        (user_id,),
    ).fetchone()
    if row:
        if row["expires_at"]:
            try:
                expires_at = datetime.fromisoformat(row["expires_at"])
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=timezone.utc)
                if expires_at <= datetime.now(timezone.utc):
                    return current_app.config["UPSTOX_ACCESS_TOKEN"] or None
            except ValueError:
                current_app.logger.error("Stored Upstox token expiry is invalid; reconnect Upstox.")
                return None
        try:
            return _fernet().decrypt(row["access_token_encrypted"].encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError) as error:
            current_app.logger.error("Could not decrypt saved Upstox token; reconnect Upstox: %s", error)
            return None
    return current_app.config["UPSTOX_ACCESS_TOKEN"] or None


def _fernet():
    secret = current_app.config["SECRET_KEY"].encode("utf-8")
    key = base64.urlsafe_b64encode(hashlib.sha256(secret).digest())
    return Fernet(key)


def save_user_token(user_id, access_token, expires_in=None):
    encrypted = _fernet().encrypt(access_token.encode("utf-8")).decode("ascii")
    expires_at = None
    if expires_in is not None:
        expires_at = (datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))).isoformat()
    db = get_db()
    db.execute(
        """INSERT INTO provider_tokens (user_id, provider, access_token_encrypted, expires_at)
           VALUES (?, 'upstox', ?, ?)
           ON CONFLICT(user_id, provider) DO UPDATE SET
           access_token_encrypted=excluded.access_token_encrypted, expires_at=excluded.expires_at,
           updated_at=CURRENT_TIMESTAMP""",
        (user_id, encrypted, expires_at),
    )
    db.commit()


def resume_saved_feed():
    rows = get_db().execute(
        "SELECT user_id FROM provider_tokens WHERE provider = 'upstox' ORDER BY updated_at DESC",
    ).fetchall()
    for row in rows:
        access_token = get_user_token(row["user_id"])
        if access_token:
            return start_feed(access_token)
    access_token = current_app.config["UPSTOX_ACCESS_TOKEN"]
    return start_feed(access_token) if access_token else feed_status()


@upstox.get("/upstox/connect")
def connect():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    client_id = current_app.config["UPSTOX_CLIENT_ID"]
    redirect_uri = current_app.config["UPSTOX_REDIRECT_URI"]
    if not client_id:
        flash("UPSTOX_CLIENT_ID is not configured.", "error")
        return redirect(url_for("trading.trading_page"))
    query = urlencode({
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
    })
    return redirect(f"{current_app.config['UPSTOX_API_BASE_URL']}/v2/login/authorization/dialog?{query}")


@upstox.get("/upstox/callback")
def callback():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    code = request.args.get("code")
    if not code:
        flash(f"Upstox authorization failed: {request.args.get('error', 'missing code')}.", "error")
        return redirect(url_for("trading.trading_page"))

    form = urlencode({
        "code": code,
        "client_id": current_app.config["UPSTOX_CLIENT_ID"],
        "client_secret": current_app.config["UPSTOX_CLIENT_SECRET"],
        "redirect_uri": current_app.config["UPSTOX_REDIRECT_URI"],
        "grant_type": "authorization_code",
    }).encode("utf-8")
    token_request = Request(
        f"{current_app.config['UPSTOX_API_BASE_URL']}/v2/login/authorization/token",
        data=form,
        headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(token_request, timeout=8) as response:
            token_payload = json.loads(response.read().decode("utf-8"))
        access_token = token_payload["access_token"]
        expires_in = token_payload.get("expires_in")
        if not isinstance(access_token, str) or not access_token:
            raise ValueError("Upstox returned an empty access token")
        if expires_in is not None and int(expires_in) <= 0:
            raise ValueError("Upstox returned an invalid token expiry")
    except (OSError, KeyError, TypeError, ValueError) as error:
        flash(f"Could not complete Upstox login: {error}.", "error")
        return redirect(url_for("trading.trading_page"))

    save_user_token(session["user_id"], access_token, expires_in)
    session["upstox_connected"] = True
    start_feed(access_token)
    flash("Upstox connected. Live market feed is starting.", "success")
    return redirect(url_for("trading.trading_page"))


@upstox.get("/upstox/status")
def status():
    if "user_id" not in session:
        return {"connected": False, "error": "login required"}, 401
    status_data = feed_status()
    status_data["connected"] = bool(get_user_token(session["user_id"])) and status_data["connected"]
    return status_data


@upstox.post("/upstox/disconnect")
def disconnect():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    db.execute("DELETE FROM provider_tokens WHERE user_id = ? AND provider = 'upstox'", (session["user_id"],))
    db.commit()
    session.pop("upstox_connected", None)
    flash("Upstox disconnected for this account.", "success")
    return redirect(url_for("trading.trading_page"))
