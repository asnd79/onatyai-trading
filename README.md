# AI Trading Commander V1 — Free Mode

A zero-API-key automatic technical scanner for research and Pocket Option Demo observation.

## Free operating mode
- Fetches BTC/USD and ETH/USD 1-minute candles from Binance's public Spot API (BTCUSDT/ETHUSDT, no key; USDT is a USD proxy).\n- Fetches forex pairs and gold through Yahoo Finance using the `yfinance` package.
- No Twelve Data key, OpenAI API key, Anthropic API key, or paid AI API is required.
- Calculates SMA 5, SMA 20, RSI 14, 1-minute/5-minute momentum, and a short-term range filter.
- Emits CALL, PUT, or NO TRADE using deterministic, inspectable technical rules.
- Can scan once per minute while the Streamlit app is open and awake.
- Stores the latest 100 signals in the active browser session.
- No Pocket Option login, broker integration, browser automation, or order placement.
- OTC is disabled. The user executes any experiment manually on Demo.

## Run on Streamlit Community Cloud
Repository: `asnd79/onatyai-trading`; branch: `main`; main file: `app.py`.
No Secrets configuration is required for the free mode.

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

## Important limitations
- Crypto uses Binance's public Spot API with USDT-quoted pairs; this is not the same as a broker's USD or OTC quote and can be unavailable in some regions. Forex and gold use Yahoo Finance through yfinance, an unofficial access method with no real-time or uptime guarantee. Both feeds are blocked when the latest completed candle is older than 180 seconds.
- Yahoo prices may differ from Pocket Option quotes; never use this feed for OTC.
- This free mode is technical-rule automation, **not ChatGPT or Claude**. Automatic independent LLM consensus requires paid API access or a separately hosted local model.
- The rules are an initial test baseline, not a proven strategy. No measured win rate, backtest, calibrated probability, or profitability claim is available.
- Free Streamlit hosting may sleep. Scanning runs only while the app session remains open and awake; it is not a 24/7 background service.
- Use Demo only. Never enter Pocket Option credentials into this application.
