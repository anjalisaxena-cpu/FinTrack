import sqlite3
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from tests.support import IsolatedDatabaseTestCase, app
from routes.upstox import get_user_token, save_user_token
from services.financial_calculations import calculate_portfolio_value, calculate_risk_score
from utils.validation import parse_date, parse_non_negative, parse_positive, parse_positive_integer


class FinTrackFlowTests(IsolatedDatabaseTestCase):
    def create_client(self):
        client = app.test_client()
        token = self.csrf_token(client)
        with client.session_transaction() as browser_session:
            browser_session["user_id"] = 1
            browser_session["user_name"] = "Test User"
        return client, token

    def test_missing_quotes_are_excluded_and_inr_uses_indian_grouping(self):
        holdings = [
            {"symbol": "INFY", "quantity": 10, "buy_price": 100},
            {"symbol": "TCS", "quantity": 2, "buy_price": 200},
        ]
        valuation = calculate_portfolio_value(
            holdings,
            lambda symbol: (
                {"price": 125, "source": "Upstox"}
                if symbol == "INFY"
                else {"price": 0, "source": "Demo fallback"}
            ),
        )

        self.assertEqual(valuation["total_invested"], 1000)
        self.assertEqual(valuation["total_current_value"], 1250)
        self.assertEqual(valuation["unpriced_symbols"], ["TCS"])
        self.assertFalse(valuation["holdings"][1]["price_available"])
        self.assertIsNone(valuation["holdings"][1]["current_value"])
        self.assertEqual(app.jinja_env.filters["inr"](944712.2), "₹9,44,712.20")

    def test_finite_number_and_date_validators_reject_malformed_values(self):
        for value in ("nan", "inf", "-inf", "text", None):
            self.assertIsNone(parse_positive(value))
        self.assertIsNone(parse_non_negative("nan"))
        self.assertIsNone(parse_positive_integer("2.5"))
        self.assertIsNone(parse_positive_integer("1e100"))
        self.assertIsNone(parse_date("not-a-date"))
        self.assertEqual(parse_positive_integer("12"), 12)

    def test_login_requires_csrf_and_succeeds_with_valid_token(self):
        client = app.test_client()
        token = self.csrf_token(client)
        connection = sqlite3.connect(app.config["DATABASE"])
        connection.execute(
            "UPDATE users SET password_hash = ? WHERE id = 1",
            (generate_password_hash("ValidPass123"),),
        )
        connection.commit()
        connection.close()

        rejected = client.post("/login", data={"email": "test@example.com", "password": "ValidPass123"})
        self.assertEqual(rejected.status_code, 400)
        response = client.post(
            "/login",
            data={
                "csrf_token": token,
                "email": "test@example.com",
                "password": "ValidPass123",
            },
        )
        self.assertEqual(response.status_code, 302)
        with client.session_transaction() as browser_session:
            self.assertEqual(browser_session["user_id"], 1)

    def test_login_is_rate_limited(self):
        client = app.test_client()
        token = self.csrf_token(client)
        statuses = [
            client.post(
                "/login",
                data={"csrf_token": token, "email": "missing@example.com", "password": "wrong"},
                environ_base={"REMOTE_ADDR": "192.0.2.77"},
            ).status_code
            for _ in range(6)
        ]
        self.assertIn(429, statuses)

    def test_logout_requires_csrf_protected_confirmation(self):
        client, _ = self.create_client()
        confirmation = client.get("/logout")
        self.assertEqual(confirmation.status_code, 200)

        rejected = client.post("/logout")
        self.assertEqual(rejected.status_code, 400)
        with client.session_transaction() as browser_session:
            self.assertEqual(browser_session["user_id"], 1)

        token = self.csrf_token(client, "/logout")
        response = client.post("/logout", data={"csrf_token": token})
        self.assertEqual(response.status_code, 302)
        with client.session_transaction() as browser_session:
            self.assertNotIn("user_id", browser_session)

    def test_buy_and_sell_use_live_server_quote_and_update_balance(self):
        client, token = self.create_client()
        connection = sqlite3.connect(app.config["DATABASE"])
        connection.execute(
            "INSERT INTO paper_accounts (user_id, virtual_balance) VALUES (1, 1000)",
        )
        connection.commit()
        connection.close()

        with patch("routes.trading._live_trade_price", return_value=100):
            bought = client.post(
                "/trading/buy",
                data={"csrf_token": token, "symbol": "INFY", "quantity": "5", "price": "1"},
            )
        self.assertEqual(bought.status_code, 302)
        account = self.read_rows("SELECT virtual_balance FROM paper_accounts WHERE user_id = 1")[0]
        holding = self.read_rows("SELECT quantity, avg_buy_price FROM paper_holdings WHERE user_id = 1")[0]
        self.assertEqual(account["virtual_balance"], 500)
        self.assertEqual(holding["quantity"], 5)
        self.assertEqual(holding["avg_buy_price"], 100)

        with patch("routes.trading._live_trade_price", return_value=120):
            sold = client.post(
                "/trading/sell",
                data={"csrf_token": token, "symbol": "INFY", "quantity": "2", "price": "1"},
            )
        self.assertEqual(sold.status_code, 302)
        account = self.read_rows("SELECT virtual_balance FROM paper_accounts WHERE user_id = 1")[0]
        holding = self.read_rows("SELECT quantity FROM paper_holdings WHERE user_id = 1")[0]
        self.assertEqual(account["virtual_balance"], 740)
        self.assertEqual(holding["quantity"], 3)

    def test_orders_reject_missing_live_quotes_and_cannot_overspend(self):
        client, token = self.create_client()
        connection = sqlite3.connect(app.config["DATABASE"])
        connection.execute(
            "INSERT INTO paper_accounts (user_id, virtual_balance) VALUES (1, 100)",
        )
        connection.commit()
        connection.close()

        with patch("routes.trading._live_trade_price", return_value=None):
            rejected_quote = client.post(
                "/trading/buy",
                data={"csrf_token": token, "symbol": "INFY", "quantity": "1"},
            )
        self.assertEqual(rejected_quote.status_code, 302)
        self.assertEqual(self.read_rows("SELECT virtual_balance FROM paper_accounts WHERE user_id = 1")[0][0], 100)

        with patch("routes.trading._live_trade_price", return_value=60):
            client.post(
                "/trading/buy",
                data={"csrf_token": token, "symbol": "INFY", "quantity": "1"},
            )
            rejected_balance = client.post(
                "/trading/buy",
                data={"csrf_token": token, "symbol": "INFY", "quantity": "1"},
            )
        self.assertEqual(rejected_balance.status_code, 302)
        self.assertEqual(self.read_rows("SELECT virtual_balance FROM paper_accounts WHERE user_id = 1")[0][0], 40)
        self.assertEqual(self.read_rows("SELECT quantity FROM paper_holdings WHERE user_id = 1")[0][0], 1)

    def test_bad_expense_and_unsupported_symbols_are_not_saved(self):
        client, token = self.create_client()
        response = client.post(
            "/expenses",
            data={
                "csrf_token": token,
                "entry_type": "transfer",
                "amount": "nan",
                "entry_date": "bad-date",
            },
        )
        self.assertEqual(response.status_code, 302)
        response = client.post(
            "/portfolio/add",
            data={
                "csrf_token": token,
                "symbol": "AAPL",
                "quantity": "1",
                "buy_price": "10",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.read_rows("SELECT id FROM expenses"), [])
        self.assertEqual(self.read_rows("SELECT id FROM portfolio"), [])

    def test_bad_goal_date_is_rejected_and_legacy_bad_date_does_not_break_page(self):
        client, token = self.create_client()
        client.post(
            "/goals",
            data={
                "csrf_token": token,
                "name": "Trip",
                "target_amount": "1000",
                "current_saved": "0",
                "monthly_contribution": "100",
                "target_date": "not-a-date",
            },
        )
        self.assertEqual(self.read_rows("SELECT id FROM goals"), [])

        connection = sqlite3.connect(app.config["DATABASE"])
        connection.execute(
            "INSERT INTO goals (user_id, name, target_amount, current_saved, target_date, monthly_contribution) "
            "VALUES (1, 'Legacy', 1000, 100, 'not-a-date', 50)",
        )
        connection.commit()
        connection.close()
        response = client.get("/goals")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Date unavailable", response.get_data(as_text=True))

    def test_timed_trade_uses_server_quote_and_expiry_refunds_stake_plus_pnl_once(self):
        client, token = self.create_client()
        connection = sqlite3.connect(app.config["DATABASE"])
        connection.execute(
            "INSERT INTO paper_accounts (user_id, virtual_balance) VALUES (1, 1000)",
        )
        connection.commit()
        connection.close()

        with patch("routes.trading._live_trade_price", return_value=100):
            response = client.post(
                "/trading/timed",
                data={
                    "csrf_token": token,
                    "symbol": "INFY",
                    "trade_type": "BUY",
                    "quantity": "2",
                    "entry_price": "1",
                    "duration_minutes": "1",
                },
            )
        self.assertEqual(response.status_code, 302)
        trade = self.read_rows("SELECT entry_price, end_time FROM timed_trades WHERE user_id = 1")[0]
        self.assertEqual(trade["entry_price"], 100)
        self.assertEqual(self.read_rows("SELECT virtual_balance FROM paper_accounts WHERE user_id = 1")[0][0], 800)

        connection = sqlite3.connect(app.config["DATABASE"])
        connection.execute(
            "UPDATE timed_trades SET end_time = '2000-01-01 00:00:00' WHERE user_id = 1",
        )
        connection.commit()
        connection.close()
        with patch("routes.trading._live_trade_price", return_value=120):
            first = client.post("/api/trading/expire", headers={"X-CSRFToken": token})
            second = client.post("/api/trading/expire", headers={"X-CSRFToken": token})
        self.assertEqual(first.get_json()["closed"], 1)
        self.assertEqual(second.get_json()["closed"], 0)
        self.assertEqual(self.read_rows("SELECT virtual_balance FROM paper_accounts WHERE user_id = 1")[0][0], 1040)

    def test_mid_trade_failure_rolls_back_balance_and_holdings(self):
        client, token = self.create_client()
        connection = sqlite3.connect(app.config["DATABASE"])
        connection.execute(
            "INSERT INTO paper_accounts (user_id, virtual_balance) VALUES (1, 1000)",
        )
        connection.commit()
        connection.close()
        original_connection = sqlite3.connect(app.config["DATABASE"])

        class FailingConnection:
            def execute(self, query, parameters=()):
                if "INSERT INTO paper_trade_history" in query:
                    raise sqlite3.OperationalError("simulated write failure")
                return original_connection.execute(query, parameters)

            def __getattr__(self, name):
                return getattr(original_connection, name)

        with self.assertLogs("routes.trading", level="ERROR"), \
                patch("routes.trading._live_trade_price", return_value=100), \
                patch("routes.trading.get_db", return_value=FailingConnection()):
            response = client.post(
                "/trading/buy",
                data={"csrf_token": token, "symbol": "INFY", "quantity": "5"},
            )
        self.assertEqual(response.status_code, 302)
        original_connection.close()
        self.assertEqual(self.read_rows("SELECT virtual_balance FROM paper_accounts WHERE user_id = 1")[0][0], 1000)
        self.assertEqual(self.read_rows("SELECT id FROM paper_holdings"), [])
        self.assertEqual(self.read_rows("SELECT id FROM paper_trade_history"), [])

    def test_upstox_tokens_are_encrypted_and_persisted(self):
        with app.app_context():
            save_user_token(1, "sensitive-access-token", 3600)
            row = self.read_rows(
                "SELECT access_token_encrypted FROM provider_tokens WHERE user_id = 1",
            )[0]
            self.assertNotEqual(row["access_token_encrypted"], "sensitive-access-token")
        with app.app_context():
            self.assertEqual(get_user_token(1), "sensitive-access-token")

    def test_finance_pages_render_with_csrf_enabled(self):
        client, _ = self.create_client()
        quote = {
            "symbol": "INFY",
            "name": "Infosys",
            "price": 100,
            "change": 0,
            "change_percent": 0,
            "source": "Upstox",
            "market_status": "Live market",
            "is_live": True,
        }
        with patch("app.get_stock", return_value=quote), \
                patch("app.get_all_stocks", return_value={"INFY": quote}), \
                patch("app.get_market_overview", return_value={}), \
                patch("routes.portfolio.get_all_stocks", return_value={"INFY": quote}), \
                patch("routes.watchlist.get_all_stocks", return_value={"INFY": quote}), \
                patch("routes.watchlist.get_stock", return_value=quote), \
                patch("routes.trading.get_all_stocks", return_value={"INFY": quote}), \
                patch("routes.trading.get_stock", return_value=quote), \
                patch("routes.trading.generate_candles", return_value=[]):
            for path in (
                "/dashboard",
                "/portfolio",
                "/expenses",
                "/goals",
                "/profile",
                "/risk",
                "/reports",
                "/chatbot",
                "/trading",
                "/market",
                "/watchlist",
                "/notifications/all",
            ):
                with self.subTest(path=path):
                    response = client.get(path)
                    self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:500])

    def test_risk_page_and_chatbot_share_the_same_score(self):
        client, token = self.create_client()
        connection = sqlite3.connect(app.config["DATABASE"])
        connection.execute(
            "INSERT INTO profiles (user_id, monthly_income, monthly_expenses, loans_emis) VALUES (1, 5000, 3000, 500)",
        )
        connection.commit()
        connection.close()
        with app.test_request_context():
            score = calculate_risk_score(1)["score"]
        risk_response = client.get("/risk")
        chatbot_response = client.post(
            "/chatbot",
            data={"csrf_token": token, "question": "What is my risk score?"},
        )
        self.assertEqual(risk_response.status_code, 200)
        self.assertEqual(chatbot_response.status_code, 200)
        self.assertIn(f"{score}/100", chatbot_response.get_data(as_text=True))
        self.assertIn(str(score), risk_response.get_data(as_text=True))
