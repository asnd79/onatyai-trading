# AI Trading Commander — Pocket Option OTC

A research and paper-trading application for **Pocket Option OTC instruments only**. The technical engine produces deterministic CALL / PUT / NO TRADE decisions from completed OTCFeed candles. Optional Gemini and Groq reviewers provide commentary; they do not override the technical decision.

**All automated trades are virtual.** The app does not log in to Pocket Option, connect to a broker account, or place real orders.

## Current operating model

- Data source: third-party OTCFeed Pocket Option OTC catalogue and candle endpoint.
- Symbols: only catalogue-listed Pocket Option OTC symbols in the `po.*_otc` format.
- Signal timeframe: completed 1-minute candles.
- Manual scanner: up to five unique OTC instruments per run.
- AUTO: opt-in, session-scoped virtual paper trading. It scans one selected pair per minute in rotation while the app session remains active. AUTO is pinned to the strict Standard entry profile; experimental relaxed rules cannot be selected for AUTO.
- AUTO request guard: 40 app-level provider requests per UTC day, retaining a two-request reserve for quota-only secondary-key failover. This remains below the documented 50-request free allowance and does not override provider-specific pair/chart limits. A cycle will not start unless at least two requests remain, allowing one primary request and one possible secondary-key attempt after an explicit quota response. This app limit is separate from OTCFeed's own plan limits.
- Secondary key: `OTCFEED_API_KEY_2` is optional. It is attempted only when OTCFeed returns the documented `daily_quota_exceeded` code. A per-minute `rate_limited` response, an unclassified HTTP 429, HTTP 401, or HTTP 403 never triggers key switching; respect `Retry-After` for minute limits and the provider's UTC reset for daily limits. Multiple keys do not increase the provider's shared account/network allowance.
- Payout: AUTO opens a virtual trade only when a valid instrument-specific payout quote is available. No universal 92% assumption is used. Payout observation time is shown only when supplied by the provider; the app never substitutes local retrieval time as provider evidence.

## Configure Streamlit Secrets

Create an OTCFeed account at https://otcfeed.com/signup and add secrets in Streamlit Community Cloud → App settings → Secrets:

```toml
OTCFEED_API_KEY = "your_primary_otcfeed_key"

# Optional: used only after an explicit primary-key quota/rate-limit response.
OTCFEED_API_KEY_2 = "your_secondary_otcfeed_key"

# Optional AI commentary providers.
GEMINI_API_KEY = "your_gemini_key"
GROQ_API_KEY = "your_groq_key"

# Optional model overrides.
# GEMINI_MODEL = "gemini-2.5-flash"
# GROQ_MODEL = "openai/gpt-oss-20b"
```

Keep keys in Streamlit Secrets only. Never commit them to GitHub or paste them into chat, screenshots, or source code. If a key is exposed, revoke it and create a replacement.

The public instrument catalogue may be available without an API key, but authenticated candle requests require an OTCFeed key. Actual provider limits and endpoint access are account/plan-specific; the provider's response is authoritative. The app does not claim that multiple keys increase the allowed quota.

## Deploy to Streamlit Community Cloud

- Repository: `asnd79/onatyai-trading`
- Branch: `main`
- Main file: `app.py`

Connect the repository in Streamlit Community Cloud, deploy the app, then configure the Secrets above. A GitHub merge does not by itself prove that the Streamlit deployment completed; verify the app's deployment status and displayed version separately.

## Run locally (Windows)

```powershell
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[test]"
streamlit run app.py
```

Run the test suite:

```powershell
pytest -q
```

GitHub Actions runs the test suite on pull requests and pushes to `main`. Provider tests use mocked responses; passing CI does not validate a live OTCFeed key, provider quota, broker quote parity, or profitability.

## Data validation and signal logic

- Excludes incomplete candles.
- Requires a sufficient history of completed candles.
- Validates timestamps, OHLC consistency, positive finite prices, minute continuity, and freshness. One-minute OTC signals are blocked when the completed candle is more than 90 seconds old. Provider candle-open timestamps are normalized to the actual completed-candle close time before signals and paper entries are timestamped.
- Blocks signals when candles are missing, malformed, or stale; it does not silently fill missing candles.
- Calculates SMA 5, SMA 20, RSI 14, 1-minute and 5-minute momentum, and a short-term range/volatility filter.
- Uses balanced weighted evidence for CALL/PUT: trend and 5-minute momentum carry more weight, RSI and 1-minute movement add support, and volatility reduces the score gradually rather than applying the former fixed 0.8% hard block. Small counter-moves (up to 0.03% over 5 minutes and 0.02% over 1 minute) receive partial opposing weight instead of automatically cancelling a setup; larger conflicts remain meaningful evidence against entry. A flat market or close directional tie remains NO TRADE. The score is not a win probability and requires out-of-sample validation.
- Gemini/Groq reviews are optional commentary and cannot change the technical engine's decision.

OTCFeed is an independent third-party data source, not an official Pocket Option API. Its candles and payout catalogue can differ from the broker's displayed or executable quotes. Compare timestamps, prices, and expiry outcomes with Pocket Option Demo before drawing conclusions.

## AUTO paper-trading safeguards

- Virtual funds only; no broker connection or real order execution.
- Maximum three open virtual trades.
- Daily virtual loss stop at 3%.
- Stop after three consecutive virtual losses.
- Adaptive position sizing between 0.25% and 1.0%.
- No Martingale.
- Requires a valid instrument-specific payout quote before opening a virtual position.
- Uses the exact completed-candle close at the one-minute expiry for settlement; if that candle is missing, the position remains open rather than using a later price. Open and pending trades are excluded from resolved win-rate calculations.

The dashboard reports descriptive statistics from settled virtual trades, including a 95% Wilson interval when enough data exists. A small sample is highly uncertain. Neither a high simulated win rate nor a passing software test establishes a durable trading edge.

## Known limitations

- AUTO runs only while the Streamlit browser session remains active; it is not a continuously hosted trading daemon.
- Streamlit Community Cloud may sleep or restart.
- Session-state trade history may not survive app restarts or new sessions. Export records when needed.
- The app-level 40-request guard is not a promise of OTCFeed availability; provider limits can stop scans earlier.
- No verified profitability, broker execution accuracy, or fixed win rate is claimed. Use Demo / virtual mode only.
