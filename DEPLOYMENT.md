# Deployment and operation — AI Trading Commander

## Deploy

1. Open https://share.streamlit.io/ and sign in with GitHub.
2. Create or open the app connected to this repository.
3. Repository: `asnd79/onatyai-trading`
4. Branch: `main`
5. Main file: `app.py`
6. Deploy, then add the required secrets in **App settings → Secrets**.

A successful GitHub merge or Actions run is not proof that Streamlit has deployed the new revision. Check the Streamlit app's deployment status and verify the running UI after each important release.

## Required and optional secrets

Required for OTC candle analysis:

```toml
OTCFEED_API_KEY = "your_primary_otcfeed_key"
```

Optional:

```toml
# Secondary data key; attempted only after an explicit quota/rate-limit
# response from the primary key. It does not bypass provider-wide limits.
OTCFEED_API_KEY_2 = "your_secondary_otcfeed_key"

# Optional AI commentary. These models cannot override CALL / PUT / NO TRADE.
GEMINI_API_KEY = "your_gemini_key"
GROQ_API_KEY = "your_groq_key"
```

Never put credentials in source files, Git commits, issue comments, or chat messages. Use Streamlit Secrets only.

## Current app workflow

- The app loads the OTCFeed Pocket Option OTC catalogue.
- Select only catalogue-listed `po.*_otc` instruments.
- Manual scanner: select up to five unique pairs and run one scan.
- AUTO: explicitly start virtual paper trading. It scans one selected pair per minute in rotation while the current browser session remains active.
- AUTO uses an internal cap of 40 provider requests per UTC day and requires at least two requests of headroom before starting a cycle. This reserve covers a primary request and a possible quota-only secondary-key attempt.
- OTCFeed's own limits remain authoritative and may stop requests before the app-level cap is reached.
- A secondary key is never used to retry generic authentication errors or unrelated plan restrictions.
- A virtual entry requires a valid payout quote for that specific instrument. The app does not assume all pairs pay 92%.

## AUTO safety controls

- Virtual paper trading only; no broker login or live order placement.
- Maximum three open virtual positions.
- Stop at 3% daily virtual loss.
- Pause after three consecutive virtual losses.
- Adaptive stake size: 0.25%–1.0%.
- No Martingale.

The simulator is session-scoped. Keep the app open and the browser session active for the one-minute scan cycle. The app may stop because of stale/malformed data, provider restrictions, request-budget exhaustion, a risk guard, or a Streamlit restart.

## Verification after deployment

1. Confirm the app opens and shows the current Pocket Option OTC interface.
2. Confirm the OTCFeed catalogue loads.
3. Confirm selected symbols are `po.*_otc` and the candle timestamps are fresh.
4. If configured, use the one-request secondary-key diagnostic; do not expose the key.
5. Compare a small number of candle prices and timestamps with Pocket Option Demo.
6. Start AUTO only in virtual mode and verify request counts, payout values, trade settlement, and risk stops.
7. Export session records if they need to be retained; session state may be lost after restart.

## Local development and tests

```powershell
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[test]"
pytest -q
streamlit run app.py
```

GitHub Actions uses mocked provider responses. CI success validates code tests, not a live OTCFeed subscription, Streamlit deployment, broker quote parity, or trading profitability.

## Limitations

OTCFeed is an independent third-party provider, not an official Pocket Option API. OTC quotes and payout data can differ from broker-displayed or executable values. Streamlit Community Cloud may sleep, and session-state history is not durable across restarts. The system has no proven fixed win rate or profitability guarantee. Use Demo / virtual mode only.
