from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from models.database import get_db
from utils.validation import parse_date, parse_positive


expenses = Blueprint("expenses", __name__)


@expenses.route("/expenses", methods=["GET", "POST"])
def expenses_page():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    user_id = session["user_id"]
    if request.method == "POST":
        form = request.form
        amount = parse_positive(form.get("amount"))
        entry_type = form.get("entry_type", "")
        entry_date = parse_date(form.get("entry_date") or date.today().isoformat())
        if amount is None or entry_type not in {"income", "expense"} or entry_date is None:
            flash("Enter a valid amount, entry type, and date.", "error")
        else:
            db.execute("INSERT INTO expenses (user_id, entry_type, category, amount, entry_date, note) VALUES (?, ?, ?, ?, ?, ?)",
                       (user_id, entry_type, form.get("category", "Other").strip() or "Other", amount,
                        entry_date.isoformat(), form.get("note", "").strip()))
            db.commit()
            flash("Entry saved.", "success")
        return redirect(url_for("expenses.expenses_page"))
    entries = db.execute("SELECT * FROM expenses WHERE user_id = ? ORDER BY entry_date DESC, id DESC", (user_id,)).fetchall()
    income = sum(row["amount"] for row in entries if row["entry_type"] == "income")
    spent = sum(row["amount"] for row in entries if row["entry_type"] == "expense")
    categories = {}
    for row in entries:
        if row["entry_type"] == "expense":
            categories[row["category"]] = categories.get(row["category"], 0) + row["amount"]
    return render_template("expenses.html", entries=entries, income=income, spent=spent,
                           savings=income - spent, categories=categories)


@expenses.post("/expenses/delete/<int:entry_id>")
def delete_expense(entry_id):
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    db.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (entry_id, session["user_id"]))
    db.commit()
    return redirect(url_for("expenses.expenses_page"))
