from pathlib import Path
import sqlite3
import threading

from flask import Flask, jsonify, redirect, render_template, request, session, url_for

from config import Config
from extensions import csrf, limiter
from models.database import close_db, get_db
from market_data import get_all_stocks, get_historical_data, get_market_overview, get_stock, get_websocket_ticks
from routes.upstox import get_user_token, resume_saved_feed
from services.financial_calculations import calculate_portfolio_value, calculate_risk_score, format_inr, latest_month_cash_flow
from routes.auth import auth
from routes.chatbot import chatbot
from routes.expenses import expenses
from routes.goals import goals
from routes.learning import learning
from routes.notifications import notifications
from routes.portfolio import portfolio
from routes.profile import profile
from routes.reports import reports
from routes.risk import risk
from routes.settings import settings_actions
from routes.trading import trading
from routes.upstox import upstox
from routes.watchlist import watchlist


app = Flask(__name__)
app.config.from_object(Config)
csrf.init_app(app)
limiter.init_app(app)
app.jinja_env.filters["inr"] = format_inr


def create_database():
    database_path = Path(app.config["DATABASE"])
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        schema_path = Path(app.root_path) / "schema.sql"
        connection.executescript(schema_path.read_text(encoding="utf-8"))
        connection.commit()
    finally:
        connection.close()


app.teardown_appcontext(close_db)
_runtime_lock = threading.Lock()
_runtime_initialized = False


def _initialize_runtime():
    global _runtime_initialized
    if _runtime_initialized:
        return
    with _runtime_lock:
        if _runtime_initialized:
            return
        create_database()
        resume_saved_feed()
        _runtime_initialized = True


@app.before_request
def initialize_runtime():
    _initialize_runtime()
app.register_blueprint(auth)
app.register_blueprint(portfolio)
app.register_blueprint(watchlist)
app.register_blueprint(profile)
app.register_blueprint(expenses)
app.register_blueprint(goals)
app.register_blueprint(risk)
app.register_blueprint(chatbot)
app.register_blueprint(learning)
app.register_blueprint(reports)
app.register_blueprint(notifications)
app.register_blueprint(trading)
app.register_blueprint(upstox)
app.register_blueprint(settings_actions)


@app.route("/")
def splash():
    return render_template("splash.html")


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))

    db = get_db()
    portfolio_rows = db.execute(
        "SELECT symbol, quantity, buy_price FROM portfolio WHERE user_id = ?",
        (session["user_id"],),
    ).fetchall()
    access_token = get_user_token(session["user_id"])
    valuation = calculate_portfolio_value(
        portfolio_rows,
        quote_getter=lambda symbol: get_stock(symbol, access_token),
    )
    profile = db.execute("SELECT * FROM profiles WHERE user_id = ?", (session["user_id"],)).fetchone()
    entries = db.execute(
        "SELECT entry_type, amount, entry_date FROM expenses WHERE user_id = ?",
        (session["user_id"],),
    ).fetchall()
    goals = db.execute("SELECT target_amount, current_saved FROM goals WHERE user_id = ?", (session["user_id"],)).fetchall()
    latest_notifications = db.execute(
        "SELECT title, message FROM notifications WHERE user_id = ? "
        "ORDER BY created_at DESC, id DESC LIMIT 3",
        (session["user_id"],),
    ).fetchall()
    unread_count = db.execute(
        "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
        (session["user_id"],),
    ).fetchone()[0]
    recorded_income, recorded_expenses = latest_month_cash_flow(entries)
    income = (profile["monthly_income"] if profile else 0) or recorded_income
    expenses = (profile["monthly_expenses"] if profile else 0) or recorded_expenses
    savings = max(income - expenses, 0)
    savings_rate = (savings / income * 100) if income else 0
    priced_rows = [row for row in valuation["holdings"] if row["price_available"]]
    total_invested = valuation["total_invested"]
    holding_count = len({row["symbol"] for row in priced_rows})
    allocation_by_symbol = {}
    for row in priced_rows:
        invested = row["quantity"] * row["buy_price"]
        allocation_by_symbol[row["symbol"]] = allocation_by_symbol.get(row["symbol"], 0) + invested
    concentration = max(allocation_by_symbol.values(), default=0)
    concentration_rate = concentration / total_invested * 100 if total_invested else 0
    debt = (profile["loans_emis"] if profile else 0) or 0
    debt_ratio = debt / income * 100 if income else 0
    goal_progress = sum((row["current_saved"] / row["target_amount"] * 100) for row in goals if row["target_amount"]) / len(goals) if goals else 0
    emergency_months = savings / expenses if expenses else 0
    health_score = round(min(100, min(savings_rate, 30) + min(holding_count * 8, 20) + min(emergency_months * 5, 20) + max(15 - debt_ratio / 4, 0) + min(goal_progress / 5, 15)))
    health_level = "Strong" if health_score >= 75 else "Growing" if health_score >= 50 else "Needs attention"
    alerts = []
    if savings_rate < 20:
        alerts.append("Your savings rate is below 20% of income.")
    if concentration_rate > 60:
        alerts.append("Your portfolio is highly concentrated in one holding.")
    if goals and any(row["current_saved"] < row["target_amount"] * 0.25 for row in goals):
        alerts.append("One of your goals is still in its early progress stage.")
    if not alerts:
        alerts.append("No urgent alerts. Keep reviewing your plan each month.")
    risk_metrics = calculate_risk_score(session["user_id"])
    return render_template("dashboard.html", total_invested=valuation["total_invested"],
                           total_current=valuation["total_current_value"],
                           total_profit_loss=valuation["total_profit_loss"],
                           total_profit_loss_percent=valuation["total_profit_loss_percent"],
                           priced_count=valuation["priced_count"],
                           unpriced_symbols=valuation["unpriced_symbols"],
                           latest_notifications=latest_notifications, unread_count=unread_count,
                           savings=savings, savings_rate=savings_rate, health_score=health_score,
                           risk_metrics=risk_metrics, health_level=health_level, alerts=alerts)


MARKET_CHART_SYMBOLS = set(Config.UPSTOX_INSTRUMENTS) | {"AAPL"}
MARKET_CHART_INTERVALS = {"1m", "5m", "15m", "1h", "1d"}


@app.route("/api/market")
def market_api():
    access_token = get_user_token(session["user_id"]) if "user_id" in session else None
    return jsonify(get_market_overview(access_token))


@app.route("/api/market/<symbol>")
def market_stock_api(symbol):
    symbol = symbol.upper().strip()
    if symbol not in MARKET_CHART_SYMBOLS:
        return jsonify({"error": "Unsupported stock symbol"}), 404
    access_token = get_user_token(session["user_id"]) if "user_id" in session else None
    stock = get_stock(symbol, access_token)
    if not stock or not stock.get("price"):
        return jsonify({"error": "Quote unavailable for this company"}), 404
    return jsonify(stock)


@app.route("/api/market/<symbol>/history")
def market_history_api(symbol):
    symbol = symbol.upper().strip()
    if symbol not in MARKET_CHART_SYMBOLS:
        return jsonify({"error": "Unsupported stock symbol"}), 404
    interval = request.args.get("interval", "1m").strip()
    if interval not in MARKET_CHART_INTERVALS:
        return jsonify({"error": "Unsupported chart interval"}), 400
    candles = get_historical_data(symbol, interval=interval, range_name=interval)
    return jsonify({
        "symbol": symbol,
        "interval": interval,
        "candles": candles,
        "history_available": bool(candles),
    })


@app.route("/api/market/<symbol>/ticks")
def market_ticks_api(symbol):
    if "user_id" not in session:
        return jsonify({"error": "login required"}), 401
    symbol = symbol.upper().strip()
    if symbol not in MARKET_CHART_SYMBOLS:
        return jsonify({"error": "Unsupported stock symbol"}), 404
    try:
        after_id = max(0, int(request.args.get("after", "0")))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid tick cursor"}), 400
    return jsonify({"symbol": symbol, "ticks": get_websocket_ticks(symbol, after_id=after_id)})


@app.route("/market")
def market():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    access_token = get_user_token(session["user_id"])
    market_data = list(get_all_stocks(access_token).values())
    return render_template(
        "market.html",
        market=market_data,
        market_overview=get_market_overview(access_token),
        watchlist_symbols=set(Config.UPSTOX_INSTRUMENTS),
    )


@app.route("/settings")
def settings():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    return render_template("settings.html")


@app.route("/notifications")
def notifications():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    return redirect(url_for("notifications.notifications_page"))


if __name__ == "__main__":
    app.run(debug=Config.DEBUG)
