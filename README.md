# AI Trading Commander V1 — Free Mode

A free technical market scanner for research and Pocket Option Demo observation. Trade execution remains manual.

## Market data sources
- **Pocket Option OTC (OTCharts):** optional third-party, read-only data source. The app fetches the current OTC instrument catalogue and 1-minute candles from OTCharts. Set the Streamlit Secret `OTCHARTS_API_KEY` to enable it.
- **Free public markets:** BTC/USD and ETH/USD from Binance public Spot API (BTCUSDT/ETHUSDT, USDT is a USD proxy) with Coinbase Exchange and Kraken fallback; forex and gold through Yahoo Finance using `yfinance`.
- OTCharts is not Pocket Option's official API and does not access a user's broker account or place trades.
- The app does not use Pocket Option login credentials, browser automation, or order placement.

## OTCharts setup
In Streamlit Community Cloud, open the app's **Settings → Secrets** and add:
```toml
OTCHARTS_API_KEY = "your_new_key_here"
```
Never commit the key to GitHub or paste it into source code, screenshots, or chat. If a key has been exposed, revoke it in OTCharts and create a replacement.

The free OTCharts API tier is described by the provider as one selected book, five instruments and 200 requests in the first month, with no live streaming. The app therefore loads the catalogue with a one-hour cache and fetches candles only when the user manually requests an analysis; it does not poll the OTC candle endpoint every minute. Check the provider's current [API reference](https://otcharts.com/api) and [pricing](https://otcharts.com/pricing), as plan limits can change.

The OTC connector:
- Uses `Authorization: Bearer` authentication.
- Requests Pocket Option's `otc` venue only and uses the exact symbol IDs returned by the live catalogue.
- Marks the source and OTC status explicitly.
- Excludes forming candles and blocks analysis if history is short, stale, malformed or contains gaps.
- Normalizes the Pocket Option venue's UTC+2 candle clock to UTC for display and freshness checks.

## Run on Streamlit Community Cloud
Repository: `asnd79/onatyai-trading`; branch: `main`; main file: `app.py`.

## Run locally (Windows)
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

## Tests
```powershell
pytest -q
```
GitHub Actions runs the automated test suite on pushes and pull requests.

## Signal logic and limitations
- Calculates SMA 5, SMA 20, RSI 14, 1-minute/5-minute momentum, and a short-term range filter.
- Emits CALL, PUT, or NO TRADE using deterministic, inspectable technical rules; it is not ChatGPT or Claude.
- No measured win rate, calibrated probability, backtest result, or profitability claim is available.
- OTCharts is a third-party data source. Its OTC quotes can differ from the broker's live screen or execution quote; compare timestamps and prices in Pocket Option Demo before interpreting signals.
- Free Streamlit hosting may sleep. Automatic scanning is only available for public free feeds while the app session remains open and awake. OTCharts free-tier analysis is manual to protect the request allowance.
- Use Demo only. Never enter Pocket Option credentials into this application.
