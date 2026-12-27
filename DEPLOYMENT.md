# Free deployment and operation

## Deploy
1. Open https://share.streamlit.io/ and sign in with GitHub.
2. Choose Create app.
3. Repository: `asnd79/onatyai-trading`
4. Branch: `main`
5. Main file: `app.py`
6. Deploy. No API Secrets are required for the free technical mode.

## Use
1. Open the deployed app.
2. Select a supported instrument (EUR/USD, GBP/USD, USD/JPY, AUD/USD, BTC/USD, ETH/USD, XAU/USD).
3. Click **Analyze now** for a one-off scan, or enable **Automatic scan**.
4. Keep the app page open and awake for one scan per minute.
5. Compare displayed timestamps and prices with Pocket Option Demo manually. Do not use OTC.

## What is free
- Streamlit Community Cloud hosting within its free-tier limits.
- Yahoo Finance data access through yfinance without an API key.
- Local deterministic technical calculations.
- No ChatGPT or Claude API calls and no API credentials.

## Limitations and safety
Yahoo Finance through yfinance is an unofficial data-access method, not a guaranteed real-time trading feed. Prices may differ from Pocket Option, and service availability or terms can change. The automatic scanner stops if the provider returns empty, malformed, or stale candles. Free hosting can sleep. No broker account connection or order execution exists. The fixed technical rules have not been shown to be profitable. Use Demo only.

## Optional future AI mode
Independent ChatGPT and Claude analysis requires their respective API credentials and may incur usage charges. This is intentionally not part of the no-cost mode.
