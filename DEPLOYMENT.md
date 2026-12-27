# Deploy and run the V1 prototype

## Free web deployment (Streamlit Community Cloud)

1. Sign in to Streamlit Community Cloud with the GitHub account that owns this repository.
2. Choose **Create app** and select repository `asnd79/onatyai-trading`.
3. Select branch `main` and main file path `app.py`.
4. Deploy. The `requirements.txt` file installs this project in editable mode and installs the app dependencies.
5. Open the generated app URL and confirm the page title is **AI Trading Commander V1**.

Deployment is not considered validated until the live app URL opens and the snapshot/prompt/assessment workflow has been manually exercised.

## Local Windows run

Install Python 3.11 or 3.12, then in PowerShell from the repository folder:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

Run automated tests:

```powershell
pytest -q
```

## Manual demo workflow with Pocket Option

1. Open Pocket Option and explicitly select **Demo** (not Real).
2. Select the same instrument in Pocket Option and in the app, for example EUR/USD only if the instrument is available in both.
3. Read the current quote from the chart and enter it as a manually observed snapshot. Record the exact timestamp with timezone and source.
4. Only tick the verification box if you actually checked that the quote, instrument, and timestamp are correct. This checkbox is a user attestation; the prototype does not independently verify the broker feed.
5. Copy the generated prompt unchanged into ChatGPT and Claude separately. Give both the same snapshot and do not share one model's answer with the other.
6. Paste each model's JSON response into its matching field and evaluate consensus.
7. Treat CALL/PUT as a research label only. If a direction is returned, compare it with the chart in the **Demo** account only. This app does not place or manage a trade.
8. Record the result separately, including the platform's quoted price, payout, entry time, expiry time, and settlement price.

## Important limitations

- V1 has no live market-data adapter. Prices are manually entered; no broker feed is connected.
- V1 has no Pocket Option API integration and does not read account balances or trade history.
- Manual AI assessments can be inconsistent and are not a substitute for a tested predictive model.
- A 60-second direction label is not validated by passing software unit tests. It requires timestamp-aligned historical testing and a prospective demo evaluation with a sufficiently large sample.
- Never enter account passwords, session cookies, API secrets, or personal documents into this repository or the app.
- Do not use real funds based on this prototype.
