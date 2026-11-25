import sqlite3

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from config import Config
from market_data import get_all_stocks, get_stock
from models.database import get_db
from routes.upstox import get_user_token

watchlist = Blueprint("watchlist", __name__)

@watchlist.get("/watchlist")
def view_watchlist():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    rows = get_db().execute("SELECT * FROM watchlist WHERE user_id = ? ORDER BY added_on DESC", (session["user_id"],)).fetchall()
    access_token = get_user_token(session["user_id"])
    market = get_all_stocks(access_token)
    items = []
    for row in rows:
        stock = get_stock(row["stock_symbol"], access_token)
        market_item = market.get(row["stock_symbol"])
        current = market_item or {"price": stock["price"] if stock else 0, "change_percent": 0, "low": 0, "high": 0}
        items.append({"id": row["id"], "symbol": row["stock_symbol"], "price": current.get("price", 0), "change": current.get("change_percent", current.get("change", 0)), "low": current.get("low", 0), "high": current.get("high", 0), "name": current.get("name", row["stock_symbol"])})
    return render_template("watchlist.html", watchlist=items)


@watchlist.post("/watchlist/add")
def add_watchlist():
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    symbol = request.form.get("stock_symbol", "").strip().upper()
    if symbol not in Config.UPSTOX_INSTRUMENTS or not get_stock(symbol, get_user_token(session["user_id"])):
        flash("Choose a supported stock.", "error")
        return redirect(url_for("watchlist.view_watchlist"))
    db = get_db()
    try:
        db.execute("INSERT INTO watchlist (user_id, stock_symbol) VALUES (?, ?)", (session["user_id"], symbol))
        db.commit()
        flash("Stock added to watchlist.", "success")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("That stock is already in your watchlist.", "error")
    return redirect(url_for("watchlist.view_watchlist"))


@watchlist.post("/watchlist/delete/<int:item_id>")
def delete_watchlist(item_id):
    if "user_id" not in session:
        return redirect(url_for("auth.login_page"))
    db = get_db()
    db.execute("DELETE FROM watchlist WHERE id = ? AND user_id = ?", (item_id, session["user_id"]))
    db.commit()
    return redirect(url_for("watchlist.view_watchlist"))
