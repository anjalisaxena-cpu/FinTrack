from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from models.database import get_db
from services.financial_calculations import monthly_cash_flows
from utils.prediction import estimate_goal
from utils.validation import parse_date, parse_non_negative, parse_positive


goals = Blueprint("goals", __name__)


@goals.route("/goals", methods=["GET", "POST"])
def goals_page():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    if request.method == "POST":
        form = request.form
        target = parse_positive(form.get("target_amount"))
        saved = parse_non_negative(form.get("current_saved") or "0")
        contribution = parse_non_negative(form.get("monthly_contribution") or "0")
        target_date = parse_date(form.get("target_date"))
        if target is None or saved is None or contribution is None or target_date is None:
            flash("Use valid goal amounts and a valid target date.", "error")
        else:
            db.execute("INSERT INTO goals (user_id, name, target_amount, current_saved, target_date, monthly_contribution) VALUES (?, ?, ?, ?, ?, ?)",
                       (session["user_id"], form.get("name", "Other").strip() or "Other", target, saved,
                        target_date.isoformat(), contribution))
            db.commit()
            flash("Goal created.", "success")
        return redirect(url_for("goals.goals_page"))
    rows = db.execute("SELECT * FROM goals WHERE user_id = ? ORDER BY target_date", (session["user_id"],)).fetchall()
    profile = db.execute("SELECT monthly_savings FROM profiles WHERE user_id = ?", (session["user_id"],)).fetchone()
    expense_entries = db.execute(
        "SELECT entry_type, amount, entry_date FROM expenses WHERE user_id = ?",
        (session["user_id"],),
    ).fetchall()
    goal_data = []
    for goal in rows:
        try:
            target_date = parse_date(goal["target_date"])
            if target_date is None:
                raise ValueError("Invalid stored goal date")
            estimate = estimate_goal(goal["target_amount"], goal["current_saved"],
                                     goal["monthly_contribution"], target_date.isoformat())
            monthly = goal["monthly_contribution"]
            completion = "On track" if monthly >= estimate["required_monthly"] and monthly > 0 else "Needs attention"
        except (TypeError, ValueError):
            estimate = {
                "remaining": max(goal["target_amount"] - goal["current_saved"], 0),
                "required_monthly": 0,
                "estimated_corpus": goal["current_saved"],
            }
            completion = "Date unavailable"
        goal_data.append({"goal": goal, "remaining": estimate["remaining"],
                          "required": estimate["required_monthly"], "completion": completion,
                          "corpus": estimate["estimated_corpus"]})
    average_progress = round(
        sum(min(goal["current_saved"] / goal["target_amount"] * 100, 100) for goal in rows if goal["target_amount"]) / len(rows),
        1,
    ) if rows else 0
    active_contributions = sum(1 for goal in rows if goal["monthly_contribution"] > 0)
    cash_flows = monthly_cash_flows(expense_entries)
    month_numbers = {}
    for month, values in cash_flows.items():
        year, month_number = (int(part) for part in month.split("-"))
        month_numbers[year * 12 + month_number] = values["income"] - values["expenses"]
    current_month = date.today().year * 12 + date.today().month
    streak_month = current_month if current_month in month_numbers else current_month - 1
    savings_streak = 0
    while streak_month in month_numbers and month_numbers[streak_month] > 0 and savings_streak < 12:
        savings_streak += 1
        streak_month -= 1
    fitness_score = round(min(100, average_progress * 0.45 + active_contributions * 12 + savings_streak * 3))
    badges = []
    if rows and average_progress >= 25:
        badges.append({"icon": "◎", "name": "Goal starter", "detail": "At least 25% average goal progress"})
    if active_contributions >= 1:
        badges.append({"icon": "↗", "name": "Consistency", "detail": "A monthly contribution is planned"})
    if savings_streak >= 3:
        badges.append({"icon": "✦", "name": "Money mindful", "detail": f"Tracked activity across {savings_streak} months"})
    if average_progress >= 75:
        badges.append({"icon": "★", "name": "Almost there", "detail": "Average goals are 75% complete"})
    monthly_target = (profile["monthly_savings"] if profile else 0) or 0
    challenge_target = round(monthly_target * 1.1, 2) if monthly_target else 5000
    challenge = {
        "title": "Stretch your monthly savings",
        "target": challenge_target,
        "description": "Aim for 10% more than your saved monthly target. Adjust this challenge to fit your real budget.",
    }
    return render_template("goals.html", goals=goal_data, fitness_score=fitness_score,
                           savings_streak=savings_streak, badges=badges,
                           challenge=challenge, average_progress=average_progress)


@goals.post("/goals/delete/<int:goal_id>")
def delete_goal(goal_id):
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    db.execute("DELETE FROM goals WHERE id = ? AND user_id = ?", (goal_id, session["user_id"]))
    db.commit()
    return redirect(url_for("goals.goals_page"))
