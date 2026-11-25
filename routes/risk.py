from flask import Blueprint, redirect, render_template, session, url_for

from models.database import get_db
from services.financial_calculations import calculate_risk_score


risk = Blueprint("risk", __name__)


@risk.get("/risk")
def risk_page():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    user_id = session["user_id"]
    goals = db.execute("SELECT name, target_amount, current_saved, target_date FROM goals WHERE user_id = ?", (user_id,)).fetchall()
    risk_metrics = calculate_risk_score(user_id)
    symbols = risk_metrics["symbols"]
    savings_rate = risk_metrics["savings_rate"]
    concentration_rate = risk_metrics["concentration_rate"]
    debt_ratio = risk_metrics["debt_ratio"]
    emergency_months = risk_metrics["emergency_months"]
    emergency_target = 6
    emergency_status = "Strong" if emergency_months >= emergency_target else "Building" if emergency_months >= 3 else "Needs attention"
    diversification_score = risk_metrics["diversification_score"]
    goal_progress = round(sum((goal["current_saved"] / goal["target_amount"] * 100) for goal in goals if goal["target_amount"]) / len(goals), 1) if goals else 0
    score = risk_metrics["score"]
    level = risk_metrics["level"]
    notes = []
    recommendations = []
    alerts = []
    if concentration_rate > 60:
        notes.append("Your portfolio is highly concentrated in one holding.")
        alerts.append("Concentration alert: one holding represents more than 60% of invested value.")
        recommendations.append("Review diversification across companies or sectors before adding more to the largest holding.")
    if savings_rate < 20:
        notes.append("Your savings rate is low compared with your current income.")
        alerts.append("Savings alert: your current savings rate is below 20%.")
        recommendations.append("Review your largest expense categories and set a realistic automatic savings transfer.")
    if debt_ratio > 35:
        alerts.append("Debt alert: EMI payments are above 35% of recorded income.")
        recommendations.append("Prioritize a repayment plan while keeping a small emergency buffer protected.")
    if emergency_status != "Strong":
        recommendations.append("Build toward an emergency reserve before increasing higher-risk investments.")
    if goals and goal_progress < 50:
        alerts.append("Goal alert: your average goal progress is still below 50%.")
        recommendations.append("Compare each goal's required monthly saving with your current monthly surplus.")
    if not notes:
        notes.append("Your current mix shows a reasonable starting balance.")
    if not recommendations:
        recommendations.append("Continue reviewing your plan monthly and rebalance only after considering your goals and time horizon.")
    if not alerts:
        alerts.append("No urgent financial alerts based on the information currently stored.")

    allocation_rows = db.execute(
        "SELECT symbol, SUM(quantity * buy_price) AS value FROM portfolio WHERE user_id = ? GROUP BY symbol ORDER BY value DESC",
        (user_id,),
    ).fetchall()
    invested = sum(row["value"] for row in allocation_rows)
    allocation_data = [
        {"label": row["symbol"], "value": round(row["value"], 2),
         "percentage": round(row["value"] / invested * 100, 1) if invested else 0}
        for row in allocation_rows
    ]
    return render_template("risk.html", level=level, score=round(score), symbols=symbols,
                           concentration=round(concentration_rate, 1), savings_rate=round(savings_rate, 1),
                           debt_ratio=round(debt_ratio, 1), emergency_months=round(emergency_months, 1),
                           emergency_status=emergency_status, diversification_score=diversification_score,
                           goal_progress=goal_progress, allocation_data=allocation_data, notes=notes,
                           recommendations=recommendations, alerts=alerts)
