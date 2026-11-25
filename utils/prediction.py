from datetime import date


def estimate_goal(target_amount, current_saved, monthly_contribution, target_date, annual_return=0.08):
    months = max((date.fromisoformat(target_date) - date.today()).days / 30.44, 0)
    monthly_rate = annual_return / 12
    if monthly_rate and months:
        corpus = current_saved * (1 + monthly_rate) ** months + monthly_contribution * (((1 + monthly_rate) ** months - 1) / monthly_rate)
    else:
        corpus = current_saved + monthly_contribution * months
    remaining = max(target_amount - current_saved, 0)
    required = remaining / months if months else remaining
    return {"months": round(months, 1), "remaining": round(remaining, 2), "required_monthly": round(required, 2), "estimated_corpus": round(corpus, 2)}
