# AI Trading Commander V1

Automated research-only market analysis and signal consensus dashboard.

## Current V1 design
- 1-minute completed-candle analysis for supported forex, crypto, and commodity symbols.
- Twelve Data REST API provides OHLC candles; timestamps are requested in UTC.
- OpenAI API and Anthropic API independently assess the exact same immutable market snapshot.
- CALL or PUT is shown only when both models agree and deterministic data-quality checks pass; otherwise NO TRADE.
- Automatic scan can run once per minute while the Streamlit app remains open.
- OTC is disabled. No Pocket Option login, browser scraping, broker connection, or order placement.
- The user reviews the signal and executes any Demo experiment manually.

## Required API credentials
Configure these in Streamlit Community Cloud → App settings → Secrets, or as environment variables for local use:

```toml
TWELVE_DATA_API_KEY = "your_market_data_key"
OPENAI_API_KEY = "your_openai_api_key"
ANTHROPIC_API_KEY = "your_anthropic_api_key"
OPENAI_MODEL = "gpt-6.3-astra"
ANTHROPIC_MODEL = "claude-opus-5-6"
```

The model IDs can be overridden to match models enabled for the user's API accounts. API usage is billed separately from ChatGPT and Claude web subscriptions. Never commit real keys to GitHub or paste them into chat.

## Run locally (Windows)
Use Python 3.11 or 3.12:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

## Validation
Run `pytest -q`. GitHub Actions runs tests on pushes and pull requests. A green software test run does not validate predictive performance.

## Important limitations
- Twelve Data feed timestamps/prices may differ from Pocket Option, especially OTC or broker-specific quotes. OTC is not supported.
- Free market-data plans have quotas, rate limits, symbol entitlements, and possible delays; verify current plan access with the provider.
- Continuous scanning occurs only while the app is awake/open and configured; free hosting may sleep.
- One scan may call both paid model APIs. Keep the auto-scan toggle off until you understand usage and costs.
- No backtest, measured win rate, calibrated confidence, or profitability claim is included in this prototype.
- Do not use real funds based on unvalidated outputs. Start with Pocket Option Demo only.
