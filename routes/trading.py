import logging
import math
import sqlite3
from datetime import datetime, timedelta

from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

from config import Config
from market_data import generate_candles, get_all_stocks, get_stock, get_websocket_ticks
from models.database import get_db
from routes.upstox import get_user_token
from utils.validation import parse_positive, parse_positive_integer


trading = Blueprint("trading", __name__)
logger = logging.getLogger(__name__)
STARTING_BALANCE = 1000000.0
ALLOWED_DURATIONS = {1, 5, 15, 30, 60}


def get_or_create_account(db, user_id):
    account = db.execute(
        "SELECT * FROM paper_accounts WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if account is None:
        db.execute(
            "INSERT INTO paper_accounts (user_id, virtual_balance) VALUES (?, ?)",
            (user_id, STARTING_BALANCE),
        )
        db.commit()
        account = db.execute(
            "SELECT * FROM paper_accounts WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    return account


def get_portfolio_rows(db, user_id, access_token=None):
    holdings = db.execute(
        "SELECT * FROM paper_holdings WHERE user_id = ? ORDER BY updated_at DESC",
        (user_id,),
    ).fetchall()
    rows = []
    total_invested = 0.0
    total_current = 0.0
    for row in holdings:
        quote = get_stock(row["symbol"], access_token)
        current_price = parse_positive(quote.get("price")) if quote else None
        price_available = current_price is not None and quote.get("source") != "Demo fallback"
        invested = float(row["quantity"]) * float(row["avg_buy_price"])
        current_value = float(row["quantity"]) * current_price if price_available else None
        pnl = current_value - invested if price_available else None
        if price_available:
            total_invested += invested
            total_current += current_value
        rows.append({
            "id": row["id"],
            "symbol": row["symbol"],
            "quantity": row["quantity"],
            "avg_buy_price": float(row["avg_buy_price"]),
            "current_price": current_price if price_available else None,
            "invested_value": invested if price_available else None,
            "current_value": current_value,
            "pnl": pnl,
            "pnl_percent": (pnl / invested * 100) if price_available and invested else None,
            "price_available": price_available,
        })
    return rows, total_invested, total_current


def _live_trade_price(symbol, user_id):
    quote = get_stock(symbol, get_user_token(user_id))
    if not quote or not quote.get("is_live"):
        return None
    return parse_positive(quote.get("price"))


def _valid_symbol(symbol):
    return symbol in Config.UPSTOX_INSTRUMENTS


@trading.get("/trading")
def trading_page():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))

    db = get_db()
    user_id = session["user_id"]
    account = get_or_create_account(db, user_id)
    requested_symbol = request.args.get("symbol", "INFY").upper().strip()
    selected_symbol = requested_symbol if _valid_symbol(requested_symbol) else "INFY"
    interval = request.args.get("interval", "1m")
    access_token = get_user_token(user_id)
    market = get_all_stocks(access_token)
    market = {symbol: quote for symbol, quote in market.items() if _valid_symbol(symbol)}
    stock = market.get(selected_symbol) or get_stock(selected_symbol, access_token)
    candles = generate_candles(selected_symbol, interval=interval, points=24, access_token=access_token)
    holdings, total_invested, total_current = get_portfolio_rows(db, user_id, access_token)
    history = db.execute(
        "SELECT * FROM paper_trade_history WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT 12",
        (user_id,),
    ).fetchall()
    active_trades = db.execute(
        "SELECT * FROM timed_trades WHERE user_id = ? AND status = 'active' ORDER BY created_at DESC",
        (user_id,),
    ).fetchall()

    return render_template(
        "trading.html",
        account=account,
        balance=account["virtual_balance"],
        market=market,
        stock=stock,
        selected_symbol=selected_symbol,
        interval=interval,
        candles=candles,
        holdings=holdings,
        total_invested=total_invested,
        total_current=total_current,
        total_pnl=total_current - total_invested,
        portfolio_price_available=any(row["price_available"] for row in holdings),
        history=history,
        active_trades=active_trades,
        has_upstox_token=bool(access_token),
    )


@trading.get("/api/trading")
def trading_api():
    if "user_id" not in session:
        return jsonify({"error": "login required"}), 401
    symbol = request.args.get("symbol", "RELIANCE").upper().strip()
    if not _valid_symbol(symbol):
        return jsonify({"error": "unsupported symbol"}), 400
    db = get_db()
    user_id = session["user_id"]
    account = get_or_create_account(db, user_id)
    access_token = get_user_token(user_id)
    holdings, total_invested, total_current = get_portfolio_rows(db, user_id, access_token)
    market = get_all_stocks(access_token)
    stock = market.get(symbol) or get_stock(symbol, access_token)
    history = db.execute(
        "SELECT * FROM paper_trade_history WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT 12",
        (user_id,),
    ).fetchall()
    return jsonify({
        "balance": account["virtual_balance"],
        "total_current": total_current,
        "total_invested": total_invested,
        "total_pnl": total_current - total_invested,
        "portfolio_price_available": any(row["price_available"] for row in holdings),
        "total_pnl_percent": ((total_current - total_invested) / total_invested * 100) if total_invested else 0,
        "selected": {
            "symbol": symbol,
            "price": stock.get("price"),
            "change": stock.get("change", 0),
            "change_percent": stock.get("change_percent", 0),
            "timestamp": stock.get("timestamp"),
            "market_status": stock.get("market_status"),
            "source": stock.get("source"),
            "is_live": stock.get("is_live", False),
        },
        "market": market,
        "candles": generate_candles(symbol, interval=request.args.get("interval", "1m"), points=24, access_token=access_token),
        "holdings": holdings,
        "history": [dict(row) for row in history],
    })


@trading.get("/api/trading/ticks")
def trading_ticks_api():
    if "user_id" not in session:
        return jsonify({"error": "login required"}), 401
    symbol = request.args.get("symbol", "INFY").upper().strip()
    if not _valid_symbol(symbol):
        return jsonify({"error": "unsupported symbol"}), 400
    try:
        after_id = max(0, int(request.args.get("after", "0")))
    except (TypeError, ValueError):
        return jsonify({"error": "invalid tick cursor"}), 400

    db = get_db()
    access_token = get_user_token(session["user_id"])
    holdings, total_invested, total_current = get_portfolio_rows(db, session["user_id"], access_token)
    quote = get_stock(symbol, access_token)
    total_pnl = total_current - total_invested
    return jsonify({
        "ticks": get_websocket_ticks(symbol, after_id=after_id),
        "quote": {
            "symbol": symbol,
            "price": quote.get("price") if quote else None,
            "change": quote.get("change", 0) if quote else 0,
            "change_percent": quote.get("change_percent", 0) if quote else 0,
            "timestamp": quote.get("timestamp") if quote else None,
            "market_status": quote.get("market_status") if quote else "Quote unavailable",
            "source": quote.get("source") if quote else None,
            "is_live": quote.get("is_live", False) if quote else False,
        },
        "holdings": holdings,
        "total_current": total_current,
        "total_invested": total_invested,
        "total_pnl": total_pnl,
        "portfolio_price_available": any(row["price_available"] for row in holdings),
        "total_pnl_percent": (total_pnl / total_invested * 100) if total_invested else 0,
    })


@trading.post("/trading/buy")
def buy_stock():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))

    user_id = session["user_id"]
    symbol = request.form.get("symbol", "").upper().strip()
    quantity = parse_positive_integer(request.form.get("quantity"))
    price = _live_trade_price(symbol, user_id) if _valid_symbol(symbol) else None
    if quantity is None or price is None:
        flash("Choose a supported stock with a live quote and enter a whole-number quantity.", "error")
        return redirect(url_for("trading.trading_page", symbol=symbol))
    cost = quantity * price
    if not math.isfinite(cost) or cost <= 0:
        flash("Trade value is invalid.", "error")
        return redirect(url_for("trading.trading_page", symbol=symbol))

    db = get_db()
    get_or_create_account(db, user_id)
    try:
        db.execute("BEGIN IMMEDIATE")
        debit = db.execute(
            "UPDATE paper_accounts SET virtual_balance = virtual_balance - ?, "
            "updated_at = CURRENT_TIMESTAMP WHERE user_id = ? AND virtual_balance >= ?",
            (cost, user_id, cost),
        )
        if debit.rowcount != 1:
            db.rollback()
            flash("Not enough virtual balance for this trade.", "error")
            return redirect(url_for("trading.trading_page", symbol=symbol))

        holding = db.execute(
            "SELECT * FROM paper_holdings WHERE user_id = ? AND symbol = ?",
            (user_id, symbol),
        ).fetchone()
        if holding:
            new_quantity = holding["quantity"] + quantity
            weighted_value = holding["quantity"] * holding["avg_buy_price"] + cost
            update = db.execute(
                "UPDATE paper_holdings SET quantity = ?, avg_buy_price = ?, "
                "updated_at = CURRENT_TIMESTAMP WHERE user_id = ? AND symbol = ?",
                (new_quantity, weighted_value / new_quantity, user_id, symbol),
            )
            if update.rowcount != 1:
                raise sqlite3.DatabaseError("Holding update did not affect exactly one row")
        else:
            db.execute(
                "INSERT INTO paper_holdings (user_id, symbol, quantity, avg_buy_price) VALUES (?, ?, ?, ?)",
                (user_id, symbol, quantity, price),
            )
        db.execute(
            "INSERT INTO paper_trade_history (user_id, symbol, trade_type, quantity, price, total_amount, notes) "
            "VALUES (?, ?, 'BUY', ?, ?, ?, ?)",
            (user_id, symbol, quantity, price, cost, f"Bought {quantity} shares of {symbol}"),
        )
        db.commit()
    except sqlite3.Error:
        db.rollback()
        logger.exception("Paper buy transaction failed for user %s and symbol %s", user_id, symbol)
        flash("The trade could not be completed. No account or holding changes were saved.", "error")
        return redirect(url_for("trading.trading_page", symbol=symbol))
    flash(f"BUY order placed for {quantity} {symbol} at ₹{price:.2f}.", "success")
    return redirect(url_for("trading.trading_page", symbol=symbol))


@trading.post("/trading/sell")
def sell_stock():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))

    user_id = session["user_id"]
    symbol = request.form.get("symbol", "").upper().strip()
    quantity = parse_positive_integer(request.form.get("quantity"))
    price = _live_trade_price(symbol, user_id) if _valid_symbol(symbol) else None
    if quantity is None or price is None:
        flash("Choose a supported stock with a live quote and enter a whole-number quantity.", "error")
        return redirect(url_for("trading.trading_page", symbol=symbol))
    proceeds = quantity * price
    if not math.isfinite(proceeds) or proceeds <= 0:
        flash("Trade value is invalid.", "error")
        return redirect(url_for("trading.trading_page", symbol=symbol))

    db = get_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        holding = db.execute(
            "SELECT * FROM paper_holdings WHERE user_id = ? AND symbol = ?",
            (user_id, symbol),
        ).fetchone()
        if not holding or holding["quantity"] < quantity:
            db.rollback()
            flash("You do not hold enough shares to sell.", "error")
            return redirect(url_for("trading.trading_page", symbol=symbol))

        remaining = holding["quantity"] - quantity
        if remaining > 0:
            update = db.execute(
                "UPDATE paper_holdings SET quantity = ?, updated_at = CURRENT_TIMESTAMP "
                "WHERE user_id = ? AND symbol = ? AND quantity >= ?",
                (remaining, user_id, symbol, quantity),
            )
        else:
            update = db.execute(
                "DELETE FROM paper_holdings WHERE user_id = ? AND symbol = ? AND quantity >= ?",
                (user_id, symbol, quantity),
            )
        if update.rowcount != 1:
            raise sqlite3.DatabaseError("Holding update did not affect exactly one row")
        credit = db.execute(
            "UPDATE paper_accounts SET virtual_balance = virtual_balance + ?, "
            "updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
            (proceeds, user_id),
        )
        if credit.rowcount != 1:
            raise sqlite3.DatabaseError("Account credit did not affect exactly one row")
        db.execute(
            "INSERT INTO paper_trade_history (user_id, symbol, trade_type, quantity, price, total_amount, notes) "
            "VALUES (?, ?, 'SELL', ?, ?, ?, ?)",
            (user_id, symbol, quantity, price, proceeds, f"Sold {quantity} shares of {symbol}"),
        )
        db.commit()
    except sqlite3.Error:
        db.rollback()
        logger.exception("Paper sell transaction failed for user %s and symbol %s", user_id, symbol)
        flash("The trade could not be completed. No account or holding changes were saved.", "error")
        return redirect(url_for("trading.trading_page", symbol=symbol))
    flash(f"SELL order placed for {quantity} {symbol} at ₹{price:.2f}.", "success")
    return redirect(url_for("trading.trading_page", symbol=symbol))


@trading.post("/trading/timed")
def start_timed_trade():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))

    user_id = session["user_id"]
    symbol = request.form.get("symbol", "").upper().strip()
    trade_type = request.form.get("trade_type", "").upper()
    quantity = parse_positive_integer(request.form.get("quantity"))
    duration_minutes = parse_positive_integer(request.form.get("duration_minutes"))
    entry_price = _live_trade_price(symbol, user_id) if _valid_symbol(symbol) else None
    if (
        trade_type not in {"BUY", "SELL"}
        or quantity is None
        or duration_minutes not in ALLOWED_DURATIONS
        or entry_price is None
    ):
        flash("Choose a supported stock with a live quote and valid timed trade details.", "error")
        return redirect(url_for("trading.trading_page", symbol=symbol))
    reserved_amount = quantity * entry_price
    if not math.isfinite(reserved_amount) or reserved_amount <= 0:
        flash("Trade value is invalid.", "error")
        return redirect(url_for("trading.trading_page", symbol=symbol))

    db = get_db()
    get_or_create_account(db, user_id)
    now = datetime.now()
    try:
        db.execute("BEGIN IMMEDIATE")
        debit = db.execute(
            "UPDATE paper_accounts SET virtual_balance = virtual_balance - ?, "
            "updated_at = CURRENT_TIMESTAMP WHERE user_id = ? AND virtual_balance >= ?",
            (reserved_amount, user_id, reserved_amount),
        )
        if debit.rowcount != 1:
            db.rollback()
            flash("Not enough virtual balance for the timed trade.", "error")
            return redirect(url_for("trading.trading_page", symbol=symbol))
        db.execute(
            "INSERT INTO timed_trades "
            "(user_id, symbol, trade_type, quantity, entry_price, duration_minutes, start_time, end_time, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active')",
            (
                user_id,
                symbol,
                trade_type,
                quantity,
                entry_price,
                duration_minutes,
                now.strftime("%Y-%m-%d %H:%M:%S"),
                (now + timedelta(minutes=duration_minutes)).strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        db.commit()
    except sqlite3.Error:
        db.rollback()
        logger.exception("Timed paper trade could not be created for user %s and symbol %s", user_id, symbol)
        flash("The timed trade could not be started. No balance change was saved.", "error")
        return redirect(url_for("trading.trading_page", symbol=symbol))
    flash(f"Timed {trade_type} trade started for {symbol} at ₹{entry_price:.2f}.", "success")
    return redirect(url_for("trading.trading_page", symbol=symbol))


@trading.post("/api/trading/expire")
def expire_timed_trades():
    if "user_id" not in session:
        return jsonify({"error": "login required"}), 401
    user_id = session["user_id"]
    db = get_db()
    trades = db.execute(
        "SELECT * FROM timed_trades WHERE user_id = ? AND status = 'active'",
        (user_id,),
    ).fetchall()
    closed = 0
    pending = 0
    for trade in trades:
        try:
            expired = trade["end_time"] and datetime.now() >= datetime.fromisoformat(trade["end_time"])
        except ValueError:
            logger.warning("Timed trade %s has an invalid expiry timestamp", trade["id"])
            pending += 1
            continue
        if not expired:
            continue
        exit_price = _live_trade_price(trade["symbol"], user_id)
        if exit_price is None:
            pending += 1
            continue
        notional = float(trade["entry_price"]) * trade["quantity"]
        raw_pnl = (
            (exit_price - trade["entry_price"]) * trade["quantity"]
            if trade["trade_type"] == "BUY"
            else (trade["entry_price"] - exit_price) * trade["quantity"]
        )
        pnl = max(raw_pnl, -notional)
        settlement = notional + pnl
        if not math.isfinite(settlement):
            pending += 1
            continue
        try:
            db.execute("BEGIN IMMEDIATE")
            update = db.execute(
                "UPDATE timed_trades SET status = 'closed', pnl = ?, end_time = CURRENT_TIMESTAMP "
                "WHERE id = ? AND user_id = ? AND status = 'active'",
                (pnl, trade["id"], user_id),
            )
            if update.rowcount != 1:
                db.rollback()
                continue
            credit = db.execute(
                "UPDATE paper_accounts SET virtual_balance = virtual_balance + ?, "
                "updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
                (settlement, user_id),
            )
            if credit.rowcount != 1:
                raise sqlite3.DatabaseError("Account settlement did not affect exactly one row")
            db.commit()
            closed += 1
        except sqlite3.Error:
            db.rollback()
            logger.exception("Timed trade %s settlement failed", trade["id"])
            return jsonify({"error": "Timed trade settlement failed; the trade remains available for retry."}), 500
    return jsonify({"status": "ok", "closed": closed, "pending_live_quote": pending})
