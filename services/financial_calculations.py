import math
from datetime import date

from market_data import get_stock
from models.database import get_db
from utils.validation import parse_positive


def monthly_cash_flows(entries, as_of=None):
    """Return recorded income and expenses grouped by month, excluding future dates."""
    as_of = as_of or date.today()
    current_month = as_of.strftime("%Y-%m")
    totals = {}
    for row in entries:
        try:
            entry_date = date.fromisoformat(str(row["entry_date"])[:10])
            amount = float(row["amount"] or 0)
        except (TypeError, ValueError):
            continue
        if entry_date > as_of or not math.isfinite(amount):
            continue
        month = entry_date.strftime("%Y-%m")
        if month > current_month:
            continue
        monthly = totals.setdefault(month, {"income": 0.0, "expenses": 0.0})
        if row["entry_type"] == "income":
            monthly["income"] += amount
        elif row["entry_type"] == "expense":
            monthly["expenses"] += amount
    return totals


def latest_month_cash_flow(entries, as_of=None):
    """Use the most recent month with recorded cash flow for monthly estimates."""
    totals = monthly_cash_flows(entries, as_of=as_of)
    if not totals:
        return 0.0, 0.0
    latest = totals[max(totals)]
    return latest["income"], latest["expenses"]


def calculate_portfolio_value(holdings, quote_getter=None):
    quote_getter = quote_getter or get_stock
    valued_holdings = []
    allocation_totals = {}
    total_invested = 0.0
    total_current = 0.0
    priced_count = 0
    unpriced_symbols = []

    for row in holdings:
        holding = dict(row)
        symbol = holding["symbol"]
        quantity = float(holding["quantity"])
        buy_price = float(holding["buy_price"])
        invested = quantity * buy_price
        quote = quote_getter(symbol)
        price = parse_positive(quote.get("price")) if quote else None
        if not quote or price is None or quote.get("source") == "Demo fallback":
            holding.update({
                "current_price": None,
                "invested_value": invested,
                "current_value": None,
                "profit_loss": None,
                "profit_loss_percent": None,
                "price_available": False,
            })
            unpriced_symbols.append(symbol)
        else:
            current = quantity * price
            profit = current - invested
            holding.update({
                "current_price": price,
                "invested_value": invested,
                "current_value": current,
                "profit_loss": profit,
                "profit_loss_percent": profit / invested * 100 if invested else 0,
                "price_available": True,
            })
            total_invested += invested
            total_current += current
            priced_count += 1
            allocation_totals[symbol] = allocation_totals.get(symbol, 0) + current
        valued_holdings.append(holding)

    profit = total_current - total_invested
    allocation_data = [
        {
            "symbol": symbol,
            "value": round(value, 2),
            "percentage": round(value / total_current * 100, 1) if total_current else 0,
        }
        for symbol, value in sorted(allocation_totals.items(), key=lambda item: item[1], reverse=True)
    ]
    return {
        "holdings": valued_holdings,
        "total_invested": total_invested,
        "total_current_value": total_current,
        "priced_count": priced_count,
        "total_profit_loss": profit,
        "total_profit_loss_percent": profit / total_invested * 100 if total_invested else 0,
        "allocation_data": allocation_data,
        "unpriced_symbols": sorted(set(unpriced_symbols)),
    }


def calculate_risk_score(user_id):
    db = get_db()
    holdings = db.execute(
        "SELECT symbol, quantity, buy_price FROM portfolio WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    profile = db.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
    entries = db.execute(
        "SELECT entry_type, amount, entry_date FROM expenses WHERE user_id = ?",
        (user_id,),
    ).fetchall()

    invested = sum(row["quantity"] * row["buy_price"] for row in holdings)
    allocation = {}
    for holding in holdings:
        value = holding["quantity"] * holding["buy_price"]
        allocation[holding["symbol"]] = allocation.get(holding["symbol"], 0) + value
    symbols = len(allocation)
    recorded_income, recorded_expenses = latest_month_cash_flow(entries)
    income = (profile["monthly_income"] if profile else 0) or recorded_income
    expenses = (profile["monthly_expenses"] if profile else 0) or recorded_expenses
    debt = (profile["loans_emis"] if profile else 0) or 0
    savings_rate = (income - expenses) / income * 100 if income else 0
    concentration = max(allocation.values(), default=0)
    concentration_rate = concentration / invested * 100 if invested else 0
    debt_ratio = debt / income * 100 if income else 0
    monthly_savings = max(income - expenses, 0)
    emergency_months = monthly_savings / expenses if expenses else 0
    diversification_score = round(min(100, symbols * 20, max(0, 100 - concentration_rate)))
    score = 45 + min(max(savings_rate, 0) / 3, 25) + min(
        diversification_score / 5, 20
    ) + min(emergency_months * 2, 10) - min(debt_ratio / 5, 15)
    score = round(max(0, min(100, score)))
    return {
        "score": score,
        "level": "Low" if score >= 75 else "Medium" if score >= 50 else "High",
        "symbols": symbols,
        "concentration_rate": concentration_rate,
        "savings_rate": savings_rate,
        "debt_ratio": debt_ratio,
        "emergency_months": emergency_months,
        "diversification_score": diversification_score,
    }


def format_inr(value):
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return "N/A"
    if not math.isfinite(amount):
        return "N/A"
    sign = "-" if amount < 0 else ""
    whole, fraction = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        last_three = whole[-3:]
        leading = whole[:-3]
        groups = []
        while leading:
            groups.insert(0, leading[-2:])
            leading = leading[:-2]
        whole = ",".join(groups + [last_three])
    return f"₹{sign}{whole}.{fraction}"
