# FinTrack

FinTrack is a Flask-based personal finance and investment tracker with a dashboard, market data integration, paper trading, watchlist, expense tracking, goals, risk analysis, and learning content.

## Setup

1. Open a terminal in the project folder.
2. Create a virtual environment:
   `python -m venv .venv`
3. Activate it:
   `.venv\Scripts\activate`
4. Install dependencies:
   `pip install -r requirements.txt`
5. Copy `.env.example` to `.env`. Set `FINTRACK_SECRET_KEY` to a unique random value (for example, generate one with `python -c "import secrets; print(secrets.token_hex(32))"`), then add any provider keys you use. FinTrack will not start without the secret key.
6. Start the app:
   `python app.py`

## Environment

- `FINTRACK_SECRET_KEY` – Flask secret key
- `RATELIMIT_STORAGE_URI` – optional Flask-Limiter backend; the default in-memory store is suitable for local development, while multi-worker deployments should configure a shared store such as Redis.
- `ALPHA_VANTAGE_API_KEY` – free-tier market data key from Alpha Vantage
- `TWELVE_DATA_API_KEY` – optional Twelve Data key for REST quotes and historical candles; obtain a free key at [Twelve Data](https://twelvedata.com/register)
- `UPSTOX_*` – optional Upstox OAuth configuration. When connected, FinTrack uses the Upstox OHLC Quotes V3 REST endpoint for quote snapshots and Market Data Feed V3 for exchange ticks.
- Upstox OAuth tokens are encrypted in the local database and restored after a restart. Changing `FINTRACK_SECRET_KEY` requires reconnecting Upstox.
- Trades require a live quote. Demo/reference prices are not accepted as order prices.

## Notes

- Paper trading supports the 20 NSE instruments configured in `UPSTOX_INSTRUMENTS`. The candlestick chart starts in live one-second tick mode; connect Upstox for Market Data Feed V3 exchange WebSocket ticks, or switch to historical provider candles. Lightweight Charts renders the chart. Twelve Data's free Basic plan requires an account key and limits WebSocket testing to 8 trial symbols.
- Candlestick sizes below one second group received exchange ticks; they do not create additional market updates. Without a provider quote, the app marks data unavailable rather than inventing prices or candles.
- This is a paper-trading student project and does not place real trades.
- Optional Kaggle snapshots for historical prices, technical indicators, financial-news sentiment, and risk analysis are documented in `data/kaggle`; download them separately because the datasets are excluded from this repository.
