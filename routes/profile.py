from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from models.database import get_db
from utils.validation import parse_non_negative, parse_positive_integer


profile = Blueprint("profile", __name__)


@profile.route("/profile", methods=["GET", "POST"])
def profile_page():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    user_id = session["user_id"]
    if request.method == "POST":
        form = request.form
        age_value = form.get("age", "").strip()
        age = parse_positive_integer(age_value) if age_value else None
        monthly_income = parse_non_negative(form.get("monthly_income") or "0")
        monthly_savings = parse_non_negative(form.get("monthly_savings") or "0")
        monthly_expenses = parse_non_negative(form.get("monthly_expenses") or "0")
        loans_emis = parse_non_negative(form.get("loans_emis") or "0")
        insurance_coverage = parse_non_negative(form.get("insurance_coverage") or "0")
        if (
            (age_value and age is None)
            or monthly_income is None
            or monthly_savings is None
            or monthly_expenses is None
            or loans_emis is None
            or insurance_coverage is None
        ):
            flash("Enter valid non-negative financial values and a whole-number age.", "error")
            return redirect(url_for("profile.profile_page"))
        values = (
            user_id, age, form.get("education", "").strip(),
            form.get("occupation", "").strip(), monthly_income,
            monthly_savings, monthly_expenses,
            loans_emis, form.get("financial_information", "").strip(),
            form.get("health_insurance", "").strip(), form.get("life_insurance", "").strip(),
            insurance_coverage,
        )
        db.execute("""INSERT INTO profiles
            (user_id, age, education, occupation, monthly_income, monthly_savings,
             monthly_expenses, loans_emis, financial_information, health_insurance,
             life_insurance, insurance_coverage)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET age=excluded.age, education=excluded.education,
            occupation=excluded.occupation, monthly_income=excluded.monthly_income,
            monthly_savings=excluded.monthly_savings, monthly_expenses=excluded.monthly_expenses,
            loans_emis=excluded.loans_emis, financial_information=excluded.financial_information,
            health_insurance=excluded.health_insurance, life_insurance=excluded.life_insurance,
            insurance_coverage=excluded.insurance_coverage""", values)
        db.commit()
        flash("Profile saved successfully.", "success")
        return redirect(url_for("profile.profile_page"))
    user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    details = db.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
    return render_template("profile.html", user=user, profile=details)
