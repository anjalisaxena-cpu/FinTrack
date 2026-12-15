import json
import os
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from config import Config


DEFAULT_SYMBOLS = {
    "RELIANCE": {"name": "Reliance Industries Ltd."},
    "TCS": {"name": "Tata Consultancy Services Ltd."},
    "HDFCBANK": {"name": "HDFC Bank Ltd."},
    "ICICIBANK": {"name": "ICICI Bank Ltd."},
    "INFY": {"name": "Infosys Ltd."},
    "SBIN": {"name": "State Bank of India"},
    "BHARTIARTL": {"name": "Bharti Airtel Ltd."},
    "ITC": {"name": "ITC Ltd."},
    "LT": {"name": "Larsen & Toubro Ltd."},
    "HINDUNILVR": {"name": "Hindustan Unilever Ltd."},
    "BAJFINANCE": {"name": "Bajaj Finance Ltd."},
    "KOTAKBANK": {"name": "Kotak Mahindra Bank Ltd."},
    "AXISBANK": {"name": "Axis Bank Ltd."},
    "MARUTI": {"name": "Maruti Suzuki India Ltd."},
    "SUNPHARMA": {"name": "Sun Pharmaceutical Industries Ltd."},
    "TATAMOTORS": {"name": "Tata Motors Ltd."},
    "TATASTEEL": {"name": "Tata Steel Ltd."},
    "ADANIENT": {"name": "Adani Enterprises Ltd."},
    "WIPRO": {"name": "Wipro Ltd."},
    "M&M": {"name": "Mahindra & Mahindra Ltd."},
    "AAPL": {"name": "Apple Inc."},
}


def _safe_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _parse_provider_time(value):
    if not value:
        return None
    for date_format in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return int(time.mktime(time.strptime(str(value), date_format)))
        except ValueError:
            continue
    return None

class MarketDataService:
    def __init__(self):
        self.twelve_api_key = os.environ.get("TWELVE_DATA_API_KEY", "").strip()
        self.upstox_token = os.environ.get("UPSTOX_ACCESS_TOKEN", "")
        self.upstox_base = os.environ.get("UPSTOX_API_BASE_URL", "https://api.upstox.com")
        self.twelve_base = "https://api.twelvedata.com"
        self.cache = {}
        self.market_map = DEFAULT_SYMBOLS.copy()
        self.tick_lock = threading.Lock()
        self.tick_sequence = 0
        self.latest_ticks = {}
        self.tick_history = {symbol: deque(maxlen=5000) for symbol in self.market_map}

    @staticmethod
    def normalize_symbol(symbol):
        if not symbol:
            return ""
        return str(symbol).upper().replace(" ", "")

    @staticmethod
    def _company_name_for_symbol(symbol, fallback_name):
        return fallback_name

    def _get_cached(self, key):
        data = self.cache.get(key)
        if data and time.time() - data["timestamp"] < 15:
            return data["data"]
        return None

    def _set_cached(self, key, value):
        self.cache[key] = {"timestamp": time.time(), "data": value}

    def record_websocket_tick(self, symbol, price, timestamp, previous_close=None, volume=0):
        symbol = self.normalize_symbol(symbol)
        price = _safe_float(price, 0.0)
        if not symbol or price <= 0:
            return None
        timestamp = _safe_float(timestamp, time.time())
        if timestamp > 1_000_000_000_000:
            timestamp /= 1000
        tick = {
            "symbol": symbol,
            "price": price,
            "timestamp": timestamp,
            "previous_close": _safe_float(previous_close, 0.0),
            "volume": int(_safe_float(volume, 0)),
        }
        with self.tick_lock:
            self.tick_sequence += 1
            tick["id"] = self.tick_sequence
            self.latest_ticks[symbol] = tick
            self.tick_history.setdefault(symbol, deque(maxlen=5000)).append(tick)
        return tick

    def get_websocket_ticks(self, symbol, after_id=0, limit=2000):
        symbol = self.normalize_symbol(symbol)
        with self.tick_lock:
            ticks = list(self.tick_history.get(symbol, ()))
        return [tick for tick in ticks if tick["id"] > after_id][-limit:]

    def _get_stream_quote(self, symbol):
        with self.tick_lock:
            tick = self.latest_ticks.get(symbol)
        if not tick or time.time() - tick["timestamp"] > 86400:
            return None
        previous_close = tick["previous_close"]
        if not previous_close:
            previous_close = _safe_float(self.market_map.get(symbol, {}).get("price"), tick["price"])
        change = round(tick["price"] - previous_close, 2)
        age = max(0, time.time() - tick["timestamp"])
        return {
            "symbol": symbol,
            "name": self.market_map.get(symbol, {}).get("name", symbol),
            "currency": "INR",
            "price": round(tick["price"], 2),
            "open": round(tick["price"], 2),
            "high": round(tick["price"], 2),
            "low": round(tick["price"], 2),
            "previous_close": round(previous_close, 2),
            "change": change,
            "change_percent": round(change / previous_close * 100, 2) if previous_close else 0.0,
            "volume": tick["volume"],
            "market_status": "Live ticks" if age <= 15 else "Last trade",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(tick["timestamp"])),
            "source": "Upstox stream",
            "is_live": age <= 15,
        }

    def _fetch_json(self, url):
        request = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        try:
            with urlopen(request, timeout=8) as response:
                body = response.read().decode("utf-8")
            return json.loads(body)
        except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
            return None

    def _fetch_upstox_quote(self, symbol, access_token=None):
        token = access_token or self.upstox_token
        if not token:
            return None
        instrument = Config.UPSTOX_INSTRUMENTS.get(symbol, "")
        if not instrument:
            return None
        request = Request(f"{self.upstox_base}/v2/market-quote/quote?instrument_key={instrument}", headers={"User-Agent": "FinTrack/1.0", "Accept": "application/json", "Authorization": f"Bearer {token}"})
        try:
            with urlopen(request, timeout=8) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
            return None
        quote = payload.get("data", {}).get(instrument) or payload.get("data") or {}
        if not quote:
            return None
        price = _safe_float(quote.get("last_price") or quote.get("ltp") or quote.get("close_price"), 0.0)
        previous_close = _safe_float(quote.get("previous_close") or quote.get("close_price"), price)
        change = round(price - previous_close, 2)
        change_percent = round((change / previous_close) * 100, 2) if previous_close else 0.0
        return {
            "symbol": symbol,
            "name": self.market_map.get(symbol, {}).get("name", symbol),
            "currency": "INR",
            "price": round(price, 2),
            "open": _safe_float(quote.get("open_price"), price),
            "high": _safe_float(quote.get("day_high"), price),
            "low": _safe_float(quote.get("day_low"), price),
            "previous_close": round(previous_close, 2),
            "change": change,
            "change_percent": change_percent,
            "volume": int(_safe_float(quote.get("volume"), 0)),
            "market_status": "Live market",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "source": "Upstox",
            "is_live": True,
        }

    def _twelve_symbol_for(self, symbol):
        normalized = self.normalize_symbol(symbol)
        if not normalized:
            return "", "NSE"
        if normalized in self.market_map and normalized != "AAPL":
            return normalized, "NSE"
        return normalized, "NASDAQ"

    def _fetch_upstox_ohlc_quote(self, symbol, access_token=None):
        token = access_token or self.upstox_token
        instrument = Config.UPSTOX_INSTRUMENTS.get(symbol)
        if not token or not instrument:
            return None

        query = urlencode({"instrument_key": instrument, "interval": "1d"})
        request = Request(
            f"{self.upstox_base}/v3/market-quote/ohlc?{query}",
            headers={
                "User-Agent": "FinTrack/1.0",
                "Accept": "application/json",
                "Authorization": f"Bearer {token}",
            },
        )
        try:
            with urlopen(request, timeout=8) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
            return None

        if payload.get("status") != "success":
            return None
        quote = payload.get("data", {}).get(instrument) or {}
        live_ohlc = quote.get("live_ohlc") or {}
        previous_ohlc = quote.get("prev_ohlc") or {}
        price = _safe_float(quote.get("last_price"), 0.0)
        if price <= 0:
            return None

        previous_close = _safe_float(previous_ohlc.get("close"), price)
        change = round(price - previous_close, 2)
        timestamp = _safe_float(live_ohlc.get("ts"), time.time())
        if timestamp > 1_000_000_000_000:
            timestamp /= 1000
        return {
            "symbol": symbol,
            "name": self.market_map.get(symbol, {}).get("name", symbol),
            "currency": "INR",
            "price": round(price, 2),
            "open": _safe_float(live_ohlc.get("open"), price),
            "high": _safe_float(live_ohlc.get("high"), price),
            "low": _safe_float(live_ohlc.get("low"), price),
            "previous_close": round(previous_close, 2),
            "change": change,
            "change_percent": round(change / previous_close * 100, 2) if previous_close else 0.0,
            "volume": int(_safe_float(live_ohlc.get("volume"), 0)),
            "market_status": "Live market",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(timestamp)),
            "source": "Upstox OHLC V3",
            "is_live": True,
        }

    def _fetch_twelve_data_quote(self, symbol):
        quote_symbol, exchange = self._twelve_symbol_for(symbol)
        if not quote_symbol or not self.twelve_api_key:
            return None
        query = urlencode({
            "symbol": quote_symbol,
            "exchange": exchange,
            "apikey": self.twelve_api_key,
        })
        quote_url = f"{self.twelve_base}/quote?{query}"
        payload = self._fetch_json(quote_url)
        if not payload or payload.get("status") == "error":
            return None
        name = payload.get("name") or self.market_map.get(self.normalize_symbol(symbol), {}).get("name", symbol)
        currency = str(payload.get("currency") or ("USD" if self.normalize_symbol(symbol) == "AAPL" else "INR")).upper()
        price = _safe_float(payload.get("close") or payload.get("last_price") or payload.get("price"), 0.0)
        open_price = _safe_float(payload.get("open"), price)
        high = _safe_float(payload.get("high"), price)
        low = _safe_float(payload.get("low"), price)
        previous_close = _safe_float(payload.get("previous_close"), price)
        change = _safe_float(payload.get("change"), price - previous_close)
        default_change_percent = (change / previous_close * 100) if previous_close else 0.0
        change_percent = _safe_float(payload.get("percent_change"), default_change_percent)
        volume = int(_safe_float(payload.get("volume"), 0))
        if price <= 0:
            return None
        quote_time = _safe_float(payload.get("last_quote_at") or payload.get("timestamp"), time.time())
        return {
            "symbol": self.normalize_symbol(symbol),
            "name": name,
            "currency": currency,
            "price": round(price, 2),
            "open": round(open_price, 2),
            "high": round(high, 2),
            "low": round(low, 2),
            "previous_close": round(previous_close, 2),
            "change": round(change, 2),
            "change_percent": round(change_percent, 2),
            "volume": volume,
            "market_status": "Market open" if payload.get("is_market_open") else "Market closed",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(quote_time)),
            "source": "Twelve Data",
            "is_live": bool(payload.get("is_market_open")),
        }

    def _build_fallback_quote(self, symbol, name=None):
        symbol = self.normalize_symbol(symbol)
        fallback = self.market_map.get(symbol, {"name": name or symbol})
        price = _safe_float(fallback.get("price"), 0.0)
        low = round(price * 0.99, 2)
        high = round(price * 1.01, 2)
        previous_close = price
        change = 0.0
        change_percent = 0.0
        return {
            "symbol": symbol,
            "name": fallback.get("name", symbol),
            "currency": "USD" if symbol == "AAPL" else "INR",
            "price": round(price, 2),
            "open": round(price * 0.998, 2),
            "high": high,
            "low": low,
            "previous_close": previous_close,
            "change": change,
            "change_percent": change_percent,
            "volume": 0,
            "market_status": "Demo reference" if price else "Quote unavailable",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "source": "Demo fallback",
            "is_live": False,
        }

    def get_stock(self, symbol, access_token=None):
        symbol = self.normalize_symbol(symbol)
        if not symbol:
            return None
        stream_quote = self._get_stream_quote(symbol)
        if stream_quote:
            return stream_quote
        token = access_token or self.upstox_token
        cache_key = f"quote:{symbol}:{'upstox' if token else 'public'}"
        cached = self._get_cached(cache_key)
        if cached:
            return cached
        if token:
            upstox_quote = self._fetch_upstox_ohlc_quote(symbol, access_token=token)
            if not upstox_quote:
                upstox_quote = self._fetch_upstox_quote(symbol, access_token=token)
            if upstox_quote:
                self._set_cached(cache_key, upstox_quote)
                return upstox_quote
        live_quote = self._fetch_twelve_data_quote(symbol)
        if live_quote:
            self._set_cached(cache_key, live_quote)
            return live_quote
        fallback = self._build_fallback_quote(symbol)
        self._set_cached(cache_key, fallback)
        return fallback

    def get_stocks(self, symbols=None, access_token=None):
        symbols = list(symbols or self.market_map.keys())
        with ThreadPoolExecutor(max_workers=8) as executor:
            stocks = executor.map(lambda symbol: self.get_stock(symbol, access_token=access_token), symbols)
            return dict(zip(symbols, stocks))

    def search_stocks(self, query):
        if not query:
            return self.get_stocks()
        q = str(query).strip().lower()
        results = []
        for symbol, metadata in self.market_map.items():
            if q in symbol.lower() or q in metadata["name"].lower():
                stock = self.get_stock(symbol)
                results.append({
                    "symbol": symbol,
                    "name": metadata["name"],
                    "price": stock.get("price", 0),
                    "change_percent": stock.get("change_percent", 0),
                    "source": stock.get("source", "Demo fallback"),
                })
        return results

    def get_market_overview(self, access_token=None):
        market = list(self.get_stocks(access_token=access_token).values())
        gainers = sum(1 for item in market if item.get("change_percent", 0) > 0)
        losers = sum(1 for item in market if item.get("change_percent", 0) < 0)
        unchanged = len(market) - gainers - losers
        sources = {item.get("source") for item in market}
        source_priority = ("Twelve Data", "Upstox stream", "Upstox OHLC V3", "Upstox")
        source = next((candidate for candidate in source_priority if candidate in sources), "Demo fallback")
        has_provider_quote = any(candidate != "Demo fallback" for candidate in sources)
        market_status = (
            "Open" if any(item.get("is_live") for item in market)
            else "Closed" if has_provider_quote
            else "Demo data"
        )
        return {
            "market_status": market_status,
            "total_tracked": len(market),
            "gainers": gainers,
            "losers": losers,
            "unchanged": unchanged,
            "source": source,
            "stocks": market,
        }

    def get_market_movers(self):
        market = list(self.get_stocks().values())
        sorted_items = sorted(market, key=lambda item: item.get("change_percent", 0), reverse=True)
        return {
            "gainers": sorted_items[:5],
            "losers": sorted_items[-5:][::-1],
            "most_active": sorted_items[:5],
        }

    def get_historical_data(self, symbol, interval="1d", range_name="1M"):
        symbol = self.normalize_symbol(symbol)
        if not symbol:
            return []
        cached_key = f"history:{symbol}:{interval}:{range_name}"
        cached = self._get_cached(cached_key)
        if cached:
            return cached
        quote_symbol, exchange = self._twelve_symbol_for(symbol)
        if quote_symbol and self.twelve_api_key:
            interval_map = {"1m": "1min", "5m": "5min", "15m": "15min", "1h": "1h", "1d": "1day"}
            interval_value = interval_map.get(interval, interval)
            if interval_value not in {"1min", "5min", "15min", "30min", "45min", "1h", "2h", "4h", "1day"}:
                interval_value = "5min"
            chart_query = urlencode({
                "symbol": quote_symbol,
                "interval": interval_value,
                "exchange": exchange,
                "apikey": self.twelve_api_key,
                "outputsize": {"1min": 60, "5min": 48, "15min": 32, "1h": 24, "1day": 30}.get(interval_value, 24),
            })
            chart_url = f"{self.twelve_base}/time_series?{chart_query}"
            chart_data = self._fetch_json(chart_url)
            if chart_data and chart_data.get("status") == "ok" and chart_data.get("values"):
                candles = []
                for row in chart_data.get("values", []):
                    candle_time = _parse_provider_time(row.get("datetime"))
                    close = _safe_float(row.get("close"), 0.0)
                    if candle_time is None or close <= 0:
                        continue
                    candles.append({
                        "time": candle_time,
                        "open": _safe_float(row.get("open"), close),
                        "high": _safe_float(row.get("high"), close),
                        "low": _safe_float(row.get("low"), close),
                        "close": close,
                        "volume": int(_safe_float(row.get("volume"), 0)),
                    })
                if candles:
                    candles.sort(key=lambda item: item["time"])
                    self._set_cached(cached_key, candles)
                    return candles
        return []

    def get_market_snapshot(self, symbol=None, interval="1m", access_token=None):
        if symbol:
            normalized = self.normalize_symbol(symbol)
            stock = self.get_stock(normalized, access_token=access_token)
            if not stock:
                return None
            return {
                "symbol": normalized,
                "stock": stock,
                "candles": self.get_historical_data(normalized, interval=interval, range_name="1M"),
            }
        return {
            "stocks": self.get_stocks(access_token=access_token),
            "interval": interval,
            "overview": self.get_market_overview(access_token=access_token),
        }


def get_fallback_market_data():
    service = MarketDataService()
    return [
        {
            "symbol": symbol,
            "name": data["name"],
            "price": _safe_float(data.get("price"), 0.0),
            "change": 0.0,
            "change_percent": 0.0,
            "high": 0.0,
            "low": 0.0,
            "source": "Demo fallback",
            "is_live": False,
            "market_status": "Demo data",
        }
        for symbol, data in DEFAULT_SYMBOLS.items()
    ]


if __name__ == "__main__":
    service = MarketDataService()
    print(service.get_stock("RELIANCE"))
