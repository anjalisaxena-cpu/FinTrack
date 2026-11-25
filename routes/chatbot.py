from flask import Blueprint, redirect, render_template, request, session, url_for

from models.database import get_db
from market_data import get_stock
from routes.upstox import get_user_token
from services.financial_calculations import (
    calculate_portfolio_value,
    calculate_risk_score,
    format_inr,
)


chatbot = Blueprint("chatbot", __name__)


@chatbot.route("/chatbot", methods=["GET", "POST"])
def chatbot_page():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    answer = None
    question = ""
    db = get_db()
    user_id = session["user_id"]
    holdings = db.execute(
        "SELECT symbol, quantity, buy_price FROM portfolio WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    profile = db.execute(
        "SELECT * FROM profiles WHERE user_id = ?", (user_id,)
    ).fetchone()
    entries = db.execute(
        "SELECT entry_type, amount, category FROM expenses WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    goals = db.execute(
        "SELECT name, target_amount, current_saved, monthly_contribution, target_date FROM goals WHERE user_id = ?",
        (user_id,),
    ).fetchall()

    valuation = calculate_portfolio_value(
        holdings,
        lambda symbol: get_stock(symbol, get_user_token(user_id)),
    )
    invested = valuation["total_invested"]
    current_value = valuation["total_current_value"]
    income = (profile["monthly_income"] if profile else 0) or sum(
        row["amount"] for row in entries if row["entry_type"] == "income"
    )
    expenses = (profile["monthly_expenses"] if profile else 0) or sum(
        row["amount"] for row in entries if row["entry_type"] == "expense"
    )
    savings = max(income - expenses, 0)
    savings_rate = savings / income * 100 if income else 0
    risk_metrics = calculate_risk_score(user_id)
    risk_score = risk_metrics["score"]
    risk_level = risk_metrics["level"]
    holding_count = risk_metrics["symbols"]
    concentration_rate = risk_metrics["concentration_rate"]
    if request.method == "POST":
        question = request.form.get("question", "").strip()
        text = question.lower()
        if "goal" in text:
            if goals:
                goal = min(goals, key=lambda item: max(item["target_amount"] - item["current_saved"], 0))
                remaining = max(goal["target_amount"] - goal["current_saved"], 0)
                answer = f"Your closest tracked goal is {goal['name']}. You have saved {format_inr(goal['current_saved'])} of {format_inr(goal['target_amount'])}, with an estimated {format_inr(remaining)} remaining. This is a planning estimate based on the data stored."
            else:
                answer = "You do not have a tracked goal yet. Add one on the Goals page to see its saved amount and remaining target."
        elif "diversif" in text:
            answer = "Diversification means spreading money across different investments so one holding does not dominate your result. Your current concentration is based on stored holdings, and this is educational guidance rather than professional advice."
        elif "portfolio" in text and ("value" in text or "worth" in text):
            if valuation["priced_count"]:
                answer = f"Your priced holdings have an estimated value of {format_inr(current_value)} against {format_inr(invested)} invested, for an estimated profit/loss of {format_inr(current_value - invested)}."
            else:
                answer = "Your current portfolio value is N/A because no live provider price is available."
            if valuation["unpriced_symbols"]:
                answer += " Current prices are unavailable for " + ", ".join(valuation["unpriced_symbols"]) + "; those holdings are excluded from totals."
        elif "risk score" in text:
            answer = f"Your risk score is {risk_score}/100 ({risk_level}), matching the Risk page. It considers recorded savings, diversification, emergency savings, and EMI-to-income ratio."
        elif "saving rate" in text or "savings rate" in text:
            answer = f"Your recorded savings rate is {savings_rate:.1f}%. You currently save an estimated {format_inr(savings)} from {format_inr(income)} income and {format_inr(expenses)} expenses."
        elif "how much did i save" in text or "saved" in text:
            answer = f"Based on your stored monthly records, your estimated savings are {format_inr(savings)}. This is calculated as recorded income minus recorded expenses."
        elif "risk" in text or "concentrat" in text or "risky" in text:
            answer = f"Your current estimated risk score is {risk_score}/100 ({risk_level}). You have {holding_count} distinct holding(s), and the largest holding represents about {concentration_rate:.1f}% of invested value. Diversification can reduce concentration risk, but cannot remove market risk."
        elif "sip" in text or "monthly" in text or "invest" in text:
            answer = "A SIP invests a fixed amount regularly. The future value depends on contribution, time, fees and market returns, so every projection is an estimate and not a guaranteed result."
        elif "expense" in text or "save" in text:
            answer = f"Your stored expenses total about {format_inr(expenses)}. Start by reviewing your largest recurring categories, protect an emergency buffer, and set an automatic savings transfer after income arrives."
        else:
            answer = "I can use your stored FinTrack data to explain savings, portfolio value, risk, goals, expenses, SIPs and diversification. Ask a specific question for a more useful answer."
        get_db().execute("INSERT INTO notifications (user_id, title, message) VALUES (?, ?, ?)",
                         (session["user_id"], "Chatbot topic", question))
        get_db().commit()
    return render_template("chatbot.html", question=question, answer=answer,
                           portfolio_value=current_value, savings=savings,
                           savings_rate=savings_rate, risk_level=risk_level,
                           risk_score=risk_score, goals=goals)
