import importlib
import sqlite3
import unittest
import time
from unittest.mock import patch

from tests.support import IsolatedDatabaseTestCase, app
import market_data
from upstox_feed import _handle_message


class MarketServiceContractTests(IsolatedDatabaseTestCase):
    def test_demo_quotes_do_not_include_hardcoded_infy_or_aapl_prices(self):
        svc = importlib.import_module("services.market_data_service")
        service = svc.MarketDataService()

        self.assertNotIn("price", svc.DEFAULT_SYMBOLS["INFY"])
        self.assertNotIn("price", svc.DEFAULT_SYMBOLS["AAPL"])
        fallback = service._build_fallback_quote("INFY")
        self.assertEqual(fallback["price"], 0)
        self.assertEqual(fallback["source"], "Demo fallback")
        self.assertFalse(fallback["is_live"])

    def test_company_market_api_returns_quote_and_rejects_unavailable_quote(self):
        client = app.test_client()
        quote = {"symbol": "INFY", "name": "Infosys Ltd.", "price": 101.25, "source": "Twelve Data"}

        with patch("app.get_stock", return_value=quote):
            response = client.get("/api/market/INFY")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), quote)

        with patch("app.get_stock", return_value={"symbol": "UNKNOWN", "price": 0}):
            response = client.get("/api/market/UNKNOWN")

        self.assertEqual(response.status_code, 404)

    def test_market_service_interface(self):
        svc = importlib.import_module('services.market_data_service')
        self.assertTrue(hasattr(svc, 'MarketDataService'))
        service = svc.MarketDataService()
        self.assertTrue(callable(service.get_stock))
        self.assertTrue(callable(service.get_stocks))
        self.assertTrue(callable(service.search_stocks))
        self.assertTrue(callable(service.get_market_overview))
        self.assertTrue(callable(service.get_market_movers))
        self.assertTrue(callable(service.get_historical_data))

    def test_live_quote_uses_real_market_source_when_available(self):
        svc = importlib.import_module('services.market_data_service').MarketDataService()
        stock = svc.get_stock('RELIANCE')
        self.assertIn('price', stock)
        self.assertIn('source', stock)
        self.assertTrue(isinstance(stock['price'], (int, float)))
        self.assertIn(stock.get('source'), {'Yahoo Finance', 'Upstox', 'Upstox OHLC V3', 'Demo fallback'})

    def test_twelve_data_key_and_minute_interval_are_used(self):
        service = importlib.import_module('services.market_data_service').MarketDataService()
        service.twelve_api_key = 'unit-test-key'
        quote_payload = {
            'close': '101.25', 'open': '100', 'high': '102', 'low': '99',
            'previous_close': '100', 'change': '1.25', 'percent_change': '1.25',
            'is_market_open': True,
        }
        history_payload = {
            'status': 'ok',
            'values': [
                {'datetime': '2025-01-02 09:31:00', 'open': '101', 'high': '102', 'low': '100', 'close': '101.5'},
                {'datetime': '2025-01-02 09:30:00', 'open': '100', 'high': '101', 'low': '99', 'close': '100.5'},
            ],
        }
        with patch.object(service, '_fetch_json', side_effect=[quote_payload, history_payload]) as fetch_json:
            quote = service._fetch_twelve_data_quote('AAPL')
            candles = service.get_historical_data('AAPL', interval='1m')

        self.assertEqual(quote['price'], 101.25)
        self.assertIn('apikey=unit-test-key', fetch_json.call_args_list[1].args[0])
        self.assertIn('interval=1min', fetch_json.call_args_list[1].args[0])
        self.assertLess(candles[0]['time'], candles[1]['time'])

    def test_upstox_ohlc_v3_quote_uses_bearer_auth_and_maps_candles(self):
        service = importlib.import_module('services.market_data_service').MarketDataService()
        response_body = (
            b'{"status":"success","data":{"NSE_EQ|INE009A01021":{'
            b'"last_price":101.25,"live_ohlc":{"open":100,"high":103,"low":99,'
            b'"close":101.25,"volume":700,"ts":1700000000000},'
            b'"prev_ohlc":{"open":98,"high":102,"low":97,"close":100}}}}'
        )
        with patch('services.market_data_service.urlopen') as open_url:
            open_url.return_value.__enter__.return_value.read.return_value = response_body
            quote = service._fetch_upstox_ohlc_quote('INFY', access_token='test-access-token')

        request = open_url.call_args.args[0]
        self.assertIn('/v3/market-quote/ohlc?', request.full_url)
        self.assertIn('interval=1d', request.full_url)
        self.assertIn('instrument_key=NSE_EQ%7CINE009A01021', request.full_url)
        self.assertEqual(request.get_header('Authorization'), 'Bearer test-access-token')
        self.assertEqual(quote['price'], 101.25)
        self.assertEqual(quote['open'], 100)
        self.assertEqual(quote['high'], 103)
        self.assertEqual(quote['low'], 99)
        self.assertEqual(quote['previous_close'], 100)
        self.assertEqual(quote['volume'], 700)
        self.assertEqual(quote['source'], 'Upstox OHLC V3')

    def test_history_is_empty_when_provider_has_no_candles(self):
        service = importlib.import_module('services.market_data_service').MarketDataService()
        with patch.object(service, '_fetch_json', return_value=None):
            self.assertEqual(service.get_historical_data('RELIANCE', interval='1m'), [])

    def test_market_wrapper_forwards_user_access_token(self):
        with patch.object(market_data._SERVICE, 'get_stocks', return_value={}) as get_stocks:
            market_data.get_all_stocks('test-access-token')
        get_stocks.assert_called_once_with(access_token='test-access-token')

    def test_stream_tick_updates_quote_and_incremental_history(self):
        service = importlib.import_module('services.market_data_service').MarketDataService()
        service.record_websocket_tick('INFY', 101.25, time.time(), previous_close=100.0, volume=7)

        quote = service.get_stock('INFY')
        ticks = service.get_websocket_ticks('INFY')

        self.assertEqual(quote['price'], 101.25)
        self.assertEqual(quote['source'], 'Upstox stream')
        self.assertEqual(quote['change'], 1.25)
        self.assertEqual(len(ticks), 1)
        self.assertEqual(ticks[0]['volume'], 7)

    def test_upstox_v3_ltpc_payload_is_recorded_as_exchange_tick(self):
        with patch('market_data.record_websocket_tick') as record_tick:
            _handle_message({
                'feeds': {
                    'NSE_EQ|INE009A01021': {
                        'ltpc': {'ltp': 101.25, 'ltt': '1700000000123', 'cp': 100.0, 'ltq': '7'},
                    },
                },
                'currentTs': '1700000000456',
            })

        record_tick.assert_called_once_with('INFY', 101.25, 1700000000.123, 100.0, 7)

    def test_tick_api_returns_incremental_ticks_and_live_pnl(self):
        client = app.test_client()
        with client.session_transaction() as session:
            session['user_id'] = 1
        tick = {'id': 11, 'symbol': 'INFY', 'price': 101.25, 'timestamp': time.time()}
        holding = {'symbol': 'INFY', 'quantity': 10, 'current_price': 101.25,
                   'current_value': 1012.5, 'pnl': 12.5, 'pnl_percent': 1.25,
                   'price_available': True}
        quote = {'price': 101.25, 'change': 1.25, 'change_percent': 1.25,
                 'source': 'Upstox stream', 'is_live': True}

        with patch('routes.trading.get_portfolio_rows', return_value=([holding], 1000.0, 1012.5)), \
                patch('routes.trading.get_stock', return_value=quote), \
                patch('routes.trading.get_websocket_ticks', return_value=[tick]) as get_ticks:
            response = client.get('/api/trading/ticks?symbol=INFY&after=10')

        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload['ticks'], [tick])
        self.assertEqual(payload['total_pnl'], 12.5)
        self.assertEqual(payload['total_pnl_percent'], 1.25)
        get_ticks.assert_called_once_with('INFY', after_id=10)

    def test_trading_page_renders_with_holdings(self):
        db = sqlite3.connect(app.config['DATABASE'])
        db.execute('DELETE FROM paper_holdings WHERE user_id = ?', (1,))
        db.execute('DELETE FROM paper_accounts WHERE user_id = ?', (1,))
        db.execute('INSERT INTO paper_accounts (user_id, virtual_balance) VALUES (?, ?)', (1, 1000000.0))
        db.execute(
            'INSERT INTO paper_holdings (user_id, symbol, quantity, avg_buy_price) VALUES (?, ?, ?, ?)',
            (1, 'INFY', 10, 1000.0),
        )
        db.commit()
        db.close()

        client = app.test_client()
        with client.session_transaction() as session:
            session['user_id'] = 1
            session['user_name'] = 'Test User'

        quote = {"symbol": "INFY", "name": "Infosys", "price": 1000, "change": 0,
                 "change_percent": 0, "is_live": True, "source": "Upstox"}
        with patch("routes.trading.get_all_stocks", return_value={"INFY": quote}), \
                patch("routes.trading.get_stock", return_value=quote), \
                patch("routes.trading.generate_candles", return_value=[]):
            response = client.get('/trading?symbol=INFY')
        self.assertEqual(response.status_code, 200)
        self.assertIn('Portfolio Holdings', response.get_data(as_text=True))


if __name__ == '__main__':
    unittest.main()
