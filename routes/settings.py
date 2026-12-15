from flask import Blueprint, jsonify, session

from models.database import get_db


settings_actions = Blueprint("settings_actions", __name__)


@settings_actions.get("/settings/export")
def export_user_data():
    if "user_id" not in session:
        return jsonify({"error": "login required"}), 401

    user_id = session["user_id"]
    db = get_db()
    user = db.execute(
        "SELECT id, name, email, phone, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if user is None:
        return jsonify({"error": "account not found"}), 404

    exported_tables = (
        "profiles", "portfolio", "watchlist", "expenses", "goals",
        "notifications", "user_settings", "fitness_progress", "paper_accounts",
        "paper_holdings", "paper_trade_history", "timed_trades", "chatbot_messages",
    )
    export = {"user": dict(user)}
    for table in exported_tables:
        export[table] = [
            dict(row)
            for row in db.execute(
                f"SELECT * FROM {table} WHERE user_id = ?",
                (user_id,),
            ).fetchall()
        ]

    response = jsonify(export)
    response.headers["Content-Disposition"] = 'attachment; filename="fintrack-data.json"'
    return response


@settings_actions.post("/settings/chat-history/clear")
def clear_chat_history():
    if "user_id" not in session:
        return jsonify({"error": "login required"}), 401

    db = get_db()
    user_id = session["user_id"]
    db.execute("DELETE FROM chatbot_messages WHERE user_id = ?", (user_id,))
    result = db.execute(
        "DELETE FROM notifications WHERE user_id = ? AND title = 'Chatbot topic'",
        (user_id,),
    )
    db.commit()
    return jsonify({"status": "ok", "deleted": result.rowcount})
