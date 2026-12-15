from flask import Blueprint, redirect, render_template, session, url_for

from models.database import get_db
from services.financial_calculations import latest_month_cash_flow


learning = Blueprint("learning", __name__)


LESSONS = [
    ("Budgeting basics", "A budget compares expected income with needs, wants, debt payments and savings."),
    ("Stocks and returns", "A stock represents ownership in a company. Returns can be positive or negative and are never guaranteed."),
    ("SIP and compounding", "A SIP invests regularly. Compounding can help over time, while market volatility still creates risk."),
    ("Diversification", "Holding different assets and sectors can reduce concentration risk, but it cannot remove all risk."),
    ("Emergency funds", "Build a liquid buffer for essential expenses before taking aggressive investment risk."),
]


@learning.get("/learning")
def learning_page():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    user_id = session["user_id"]
    holdings = db.execute(
        "SELECT symbol, quantity, buy_price FROM portfolio WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    profile = db.execute(
        "SELECT monthly_income, monthly_expenses FROM profiles WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    entries = db.execute(
        "SELECT entry_type, amount, entry_date FROM expenses WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    goals = db.execute(
        "SELECT id FROM goals WHERE user_id = ?", (user_id,)
    ).fetchall()

    allocation = {}
    for row in holdings:
        allocation[row["symbol"]] = allocation.get(row["symbol"], 0) + (
            row["quantity"] * row["buy_price"]
        )
    invested = sum(allocation.values())
    holding_count = len(allocation)
    largest_holding = max(allocation.values(), default=0)
    concentration = largest_holding / invested * 100 if invested else 0
    recorded_income, recorded_expenses = latest_month_cash_flow(entries)
    income = (profile["monthly_income"] if profile else 0) or recorded_income
    expenses = (profile["monthly_expenses"] if profile else 0) or recorded_expenses
    savings_rate = (income - expenses) / income * 100 if income else 0

    recommended_lessons = []
    if concentration > 60 or holding_count < 3:
        recommended_lessons.append({
            "title": "Portfolio Diversification",
            "description": "Learn how spreading investments can reduce concentration risk.",
            "reason": "Your current holdings suggest diversification is a useful next step.",
            "level": "Beginner",
            "time": "6 min",
        })
    if savings_rate < 20:
        recommended_lessons.append({
            "title": "Budgeting & Saving",
            "description": "Build a practical plan for expenses, savings and monthly surplus.",
            "reason": "Your recorded savings rate could benefit from a stronger monthly plan.",
            "level": "Beginner",
            "time": "5 min",
        })
    if not holdings:
        recommended_lessons.append({
            "title": "Stock Market Basics",
            "description": "Understand shares, prices, returns and risk before investing.",
            "reason": "Start with the foundations before building your first portfolio.",
            "level": "Beginner",
            "time": "8 min",
        })
    if goals:
        recommended_lessons.append({
            "title": "Goal-Based Investing",
            "description": "Match time horizon, monthly contributions and risk to a goal.",
            "reason": "You have active goals that can benefit from a structured investment plan.",
            "level": "Intermediate",
            "time": "7 min",
        })
    if not recommended_lessons:
        recommended_lessons.append({
            "title": "SIP & Compounding",
            "description": "See how regular investing can support long-term financial goals.",
            "reason": "A useful next topic for continuing your financial learning journey.",
            "level": "Beginner",
            "time": "6 min",
        })

    return render_template("learning.html", lessons=LESSONS,
                           recommended_lessons=recommended_lessons,
                           savings_rate=round(savings_rate, 1),
                           concentration=round(concentration, 1))
