from flask import Blueprint, redirect, render_template, session, url_for

from models.database import get_db
from market_data import get_stock
from routes.upstox import get_user_token
from services.financial_calculations import calculate_portfolio_value


reports = Blueprint("reports", __name__)


@reports.get("/reports")
def reports_page():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    user_id = session["user_id"]
    holdings = db.execute("SELECT symbol, quantity, buy_price FROM portfolio WHERE user_id = ?", (user_id,)).fetchall()
    entries = db.execute("SELECT entry_type, amount FROM expenses WHERE user_id = ?", (user_id,)).fetchall()
    goals = db.execute("SELECT target_amount, current_saved FROM goals WHERE user_id = ?", (user_id,)).fetchall()
    valuation = calculate_portfolio_value(
        holdings,
        lambda symbol: get_stock(symbol, get_user_token(user_id)),
    )
    invested = valuation["total_invested"]
    current_value = valuation["total_current_value"]
    income = sum(row["amount"] for row in entries if row["entry_type"] == "income")
    expenses = sum(row["amount"] for row in entries if row["entry_type"] == "expense")
    goal_target = sum(row["target_amount"] for row in goals)
    goal_saved = sum(row["current_saved"] for row in goals)
    return render_template("reports.html", invested=invested, current_value=current_value,
                           profit=current_value - invested, income=income, expenses=expenses, savings=income - expenses,
                           goal_target=goal_target, goal_saved=goal_saved,
                           priced_count=valuation["priced_count"],
                           unpriced_symbols=valuation["unpriced_symbols"])
