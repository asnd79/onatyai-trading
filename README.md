# AI Trading Commander — Pocket Option Edition

A research-first analysis assistant for **Pocket Option OTC only**. It provides technical signals and optional Gemini/Groq reviews. Trade execution remains manual.

## Data source

- **OTCharts Pocket Option OTC:** third-party, read-only candles and instrument catalogue. Add the Streamlit Secret `OTCHARTS_API_KEY`.
- The app uses the Pocket Option `otc` venue and exact symbol IDs returned by the provider.
- Instruments explicitly marked closed by the provider are excluded.
- The connector checks candle count, malformed prices, gaps, and freshness before calculating a signal.
- Pocket Option candle timestamps use the venue's UTC+2 clock; the connector normalizes them to UTC.
- OTCharts is not Pocket Option's official API and does not access a user's broker account or place trades.

## Optional AI reviewers

Add these Streamlit Secrets to enable independent commentary after a valid technical analysis:

```toml
OTCHARTS_API_KEY = "your_otcharts_key"
GEMINI_API_KEY = "your_gemini_key"
GROQ_API_KEY = "your_groq_key"

# Optional model overrides:
# GEMINI_MODEL = "gemini-2.5-flash"
# GROQ_MODEL = "openai/gpt-oss-20b"
```

The app also accepts `GOOGLE_API_KEY` as an alternative name for `GEMINI_API_KEY`.

Gemini and Groq receive only the verified numerical snapshot and the deterministic signal. They return a constrained review (supports / uncertain / conflicts) plus risk flags. Their commentary **never changes** the technical engine's CALL, PUT, or NO TRADE decision. Missing keys simply disable that reviewer; provider errors do not suppress the underlying technical result.

The integration uses Google's Gemini `generateContent` REST endpoint and Groq's OpenAI-compatible chat-completions endpoint. Model availability and free quotas depend on each provider's current account terms.

## Key security

Never commit API keys to GitHub or paste them into source code, screenshots, or chat. If a key has been exposed, revoke it and create a replacement. Do not send API keys to anyone.

## OTCharts usage limits

OTCharts plans and access can change. Check the provider's [API reference](https://otcharts.com/api) and [pricing](https://otcharts.com/pricing). The app loads the instrument catalogue with a 30-minute cache and fetches a candle window only when the user manually requests an analysis. It does not poll the candle endpoint on a timer, preserving the request allowance. If OTCharts returns HTTP 402, the provider is refusing the current API plan; changing Streamlit Secrets or repeatedly retrying will not resolve a plan restriction.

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
- Emits CALL, PUT, or NO TRADE using deterministic, inspectable technical rules.
- No measured win rate, calibrated probability, backtest result, or profitability claim is available.
- OTCharts is a third-party source. Its OTC quotes may differ from the broker's screen or execution quote; compare timestamps and prices in Pocket Option Demo.
- Free Streamlit hosting may sleep. Analysis runs only when the app is open and the user requests it.
- No Pocket Option login credentials, browser automation, or order placement are used. Use Demo only.
