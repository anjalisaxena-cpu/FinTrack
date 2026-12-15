from flask import Blueprint, redirect, render_template, request, session, url_for

from models.database import get_db


notifications = Blueprint("notifications", __name__)


def notification_category(title):
    text = title.lower()
    if "goal" in text:
        return "goals"
    if "portfolio" in text or "concentration" in text:
        return "portfolio"
    if "saving" in text or "expense" in text:
        return "savings"
    if "risk" in text or "health" in text:
        return "risk"
    if "ai" in text or "chatbot" in text:
        return "ai"
    if "learn" in text or "lesson" in text:
        return "learning"
    return "all"


@notifications.get("/notifications/all")
def notifications_page():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    rows = get_db().execute(
        "SELECT * FROM notifications WHERE user_id = ? ORDER BY created_at DESC",
        (session["user_id"],),
    ).fetchall()
    notification_data = [{**dict(row), "category": notification_category(row["title"])} for row in rows]
    unread_count = sum(1 for row in notification_data if not row["is_read"])
    allowed_categories = {"all", "unread", "goals", "portfolio", "savings", "risk", "ai", "learning"}
    selected_category = request.args.get("category", "all").lower()
    if selected_category not in allowed_categories:
        selected_category = "all"
    if selected_category == "unread":
        notification_data = [row for row in notification_data if not row["is_read"]]
    elif selected_category != "all":
        notification_data = [row for row in notification_data if row["category"] == selected_category]
    return render_template("notifications.html", notifications=notification_data,
                           unread_count=unread_count, selected_category=selected_category)


@notifications.post("/notifications/read/<int:notification_id>")
def mark_read(notification_id):
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    db.execute("UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?",
               (notification_id, session["user_id"]))
    db.commit()
    return redirect(request.referrer or url_for("notifications.notifications_page"))


@notifications.post("/notifications/read-all")
def mark_all_read():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    db.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (session["user_id"],))
    db.commit()
    return redirect(request.referrer or url_for("notifications.notifications_page"))


@notifications.post("/notifications/delete/<int:notification_id>")
def delete_notification(notification_id):
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    db.execute("DELETE FROM notifications WHERE id = ? AND user_id = ?",
               (notification_id, session["user_id"]))
    db.commit()
    return redirect(request.referrer or url_for("notifications.notifications_page"))
