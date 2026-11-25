from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from config import Config
from market_data import get_all_stocks, get_stock
from models.database import get_db
from routes.upstox import get_user_token
from services.financial_calculations import calculate_portfolio_value
from utils.validation import parse_positive, parse_positive_integer


portfolio = Blueprint("portfolio", __name__)


@portfolio.get("/portfolio")
def portfolio_page():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    rows = get_db().execute("SELECT * FROM portfolio WHERE user_id = ? ORDER BY created_at DESC", (session["user_id"],)).fetchall()
    access_token = get_user_token(session["user_id"])
    valuation = calculate_portfolio_value(rows, lambda symbol: get_stock(symbol, access_token))
    holdings = valuation["holdings"]
    total_invested = valuation["total_invested"]
    total_current = valuation["total_current_value"]
    profit = valuation["total_profit_loss"]
    allocation_data = valuation["allocation_data"]
    priced_holdings = [holding for holding in holdings if holding["price_available"]]
    highest_return = max(priced_holdings, key=lambda holding: holding["profit_loss_percent"], default=None)
    if not holdings:
        portfolio_insight = "Your investment journey starts here. Add your first holding to begin tracking performance."
    elif not priced_holdings:
        portfolio_insight = "Current market prices are unavailable. These holdings are excluded from portfolio totals until a quote is available."
    elif profit > 0 and highest_return:
        portfolio_insight = f"Your portfolio is currently in profit. {highest_return['symbol']} has the highest estimated return at {highest_return['profit_loss_percent']:.2f}%."
    elif profit < 0:
        portfolio_insight = "Your portfolio is currently below its invested amount. Review each holding and your time horizon before making changes."
    else:
        portfolio_insight = f"Your portfolio has {len(holdings)} active holding(s) and is currently near its invested amount."
    return render_template("portfolio.html", holdings=holdings, stocks=get_all_stocks(access_token),
                           total_invested=total_invested, total_current_value=total_current,
                           total_profit_loss=profit,
                           total_profit_loss_percent=profit / total_invested * 100 if total_invested else 0,
                           allocation_data=allocation_data, portfolio_insight=portfolio_insight,
                           fallback_symbols=valuation["unpriced_symbols"],
                           priced_count=valuation["priced_count"])


@portfolio.post("/portfolio/add")
def add_stock():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    symbol = request.form.get("symbol", "").upper().strip()
    quantity = parse_positive_integer(request.form.get("quantity"))
    buy_price = parse_positive(request.form.get("buy_price"))
    if symbol not in Config.UPSTOX_INSTRUMENTS or quantity is None or buy_price is None:
        flash("Choose a valid stock and enter positive quantity and price.", "error")
        return redirect(url_for("portfolio.portfolio_page"))
    stock = get_stock(symbol, get_user_token(session["user_id"]))
    if not stock:
        flash("The selected stock is unavailable from the market provider.", "error")
        return redirect(url_for("portfolio.portfolio_page"))
    db = get_db()
    db.execute("INSERT INTO portfolio (user_id, symbol, company_name, quantity, buy_price) VALUES (?, ?, ?, ?, ?)",
               (session["user_id"], symbol, stock["name"], quantity, buy_price))
    db.commit()
    flash(f"{symbol} added to your portfolio.", "success")
    return redirect(url_for("portfolio.portfolio_page"))


@portfolio.post("/portfolio/delete/<int:holding_id>")
def delete_stock(holding_id):
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    db.execute("DELETE FROM portfolio WHERE id = ? AND user_id = ?", (holding_id, session["user_id"]))
    db.commit()
    return redirect(url_for("portfolio.portfolio_page"))


@portfolio.post("/portfolio/update/<int:holding_id>")
def update_stock(holding_id):
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    quantity = parse_positive_integer(request.form.get("quantity"))
    buy_price = parse_positive(request.form.get("buy_price"))
    if quantity is None or buy_price is None:
        flash("Quantity and buy price must be greater than zero.", "error")
        return redirect(url_for("portfolio.portfolio_page"))
    db = get_db()
    db.execute("UPDATE portfolio SET quantity = ?, buy_price = ? WHERE id = ? AND user_id = ?",
               (quantity, buy_price, holding_id, session["user_id"]))
    db.commit()
    return redirect(url_for("portfolio.portfolio_page"))
