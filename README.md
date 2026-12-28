# AI Trading Commander — Pocket Option Edition

A research-first analysis assistant for **Pocket Option OTC only**. It provides deterministic technical signals and optional Gemini/Groq reviews. Trade execution remains manual.

## Market data: OTCFeed (free tier)

The app uses the independent OTCFeed API for Pocket Option-specific OTC candles. Pocket Option does not publish an official public OTC market-data API.

1. Create a free account at https://otcfeed.com/signup.
2. Copy the API key from the account page (keep it private).
3. Add this Streamlit Secret:

```toml
OTCFEED_API_KEY = "your_otcfeed_key"
GEMINI_API_KEY = "your_gemini_key"
GROQ_API_KEY = "your_groq_key"

# Optional model overrides:
# GEMINI_MODEL = "gemini-2.5-flash"
# GROQ_MODEL = "openai/gpt-oss-20b"
```

The public symbol catalogue is read without an API key. Authenticated candle requests use the free plan limits published by OTCFeed: up to five different Pocket Option pairs per UTC day, 50 requests per day, 60 requests per minute, up to three days of history, and no live stream. The app requests candles only after a manual Analyze click; it does not poll in the background. A sixth distinct pair or excess requests can be refused by the provider.

The connector accepts only Pocket Option symbols (po.*_otc), uses UTC candle-open timestamps, excludes incomplete candles, validates OHLC values and minute continuity, and blocks stale or malformed data. It never fills missing candles. Compare prices and candle closes against Pocket Option Demo before relying on analysis. OTCFeed is independent and is not affiliated with Pocket Option.

## Optional AI reviewers

Gemini and Groq receive only the verified numerical snapshot and the deterministic signal. They return a constrained review (supports / uncertain / conflicts) plus risk flags. Their commentary **never changes** the technical engine's CALL, PUT, or NO TRADE decision. Missing keys simply disable that reviewer; provider errors do not suppress the underlying technical result.

The integration uses Google's Gemini generateContent REST endpoint and Groq's OpenAI-compatible chat-completions endpoint. Model availability and free quotas depend on each provider's current account terms.

## Key security

Never commit API keys to GitHub or paste them into source code, screenshots, or chat. If a key has been exposed, revoke it and create a replacement. Do not send API keys to anyone.

## Run on Streamlit Community Cloud

Repository: asnd79/onatyai-trading; branch: main; main file: app.py.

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

GitHub Actions runs the automated test suite on pushes and pull requests. Connector tests use mocked provider responses; they do not replace a live API and Demo comparison.

## Signal logic and limitations

- Calculates SMA 5, SMA 20, RSI 14, 1-minute/5-minute momentum, and a short-term range filter.
- Emits CALL, PUT, or NO TRADE using deterministic, inspectable technical rules.
- No measured win rate, calibrated probability, backtest result, or profitability claim is available.
- Third-party OTC prices can differ from the broker's screen or execution quote. Validate timestamps and prices in Pocket Option Demo.
- Free Streamlit hosting may sleep. Analysis runs only when the app is open and the user manually requests it.
- No Pocket Option login credentials, browser automation, or order placement are used. Use Demo only.

## Statistical performance validation (AUTO paper trading)

The AUTO dashboard reports results only from **closed virtual trades**. It excludes open and pending trades from win-rate calculations and reports ties separately. The win rate is accompanied by a 95% Wilson score interval, which makes uncertainty visible for small samples. Results are also separated by OTC symbol.

Where settlement records contain stake, payout and P/L, the dashboard calculates net virtual P/L, ROI, expectancy per closed trade, profit factor and an estimated break-even win rate from the simulator's configured payout assumption (currently 80%). These are descriptive paper-simulation statistics, not a verified Pocket Option broker result.

A sample of fewer than 30 resolved wins/losses is explicitly labelled very small. Even a larger sample does not establish a durable edge by itself: continue forward testing, check performance across pairs and time periods, and account for OTCFeed-to-broker quote differences. A confidence interval quantifies sampling uncertainty; it does not guarantee future outcomes.

The current Streamlit session stores the journal in session state. Export the CSV to preserve a copy; records may not survive an app restart or a new session. Durable storage and historical backtesting against a validated OTC candle archive remain separate work items.
