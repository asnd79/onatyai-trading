# Deploy and configure AI Trading Commander V1

## 1. Deploy to Streamlit Community Cloud
1. Sign in at https://share.streamlit.io/ with the GitHub account that owns this repository.
2. Choose **Create app**.
3. Select repository `asnd79/onatyai-trading`, branch `main`, main file `app.py`.
4. Deploy and wait for the app to finish installing.

## 2. Configure API credentials
In the deployed app, open **App settings → Secrets** and add:

```toml
TWELVE_DATA_API_KEY = "your_twelve_data_key"
OPENAI_API_KEY = "your_openai_api_key"
ANTHROPIC_API_KEY = "your_anthropic_api_key"
OPENAI_MODEL = "gpt-6.3-astra"
ANTHROPIC_MODEL = "claude-opus-5-6"
```

Use API keys created in the providers' developer platforms. ChatGPT Plus/Free and Claude Free/Pro web subscriptions do not automatically include API credits. API calls may incur separate charges. Never commit secrets to GitHub or share them in chat. Model names are configurable and must be enabled for the corresponding API account.

Twelve Data documents its REST time-series endpoint and requires an API key. Review current symbol coverage, delay, rate limits, quotas, and licensing before relying on it:
https://twelvedata.com/docs

## 3. Automatic operation
1. Open the app and confirm all three connections show **Key configured**.
2. Select a supported instrument. Do not select OTC instruments.
3. Press **Run analysis now** for a single test.
4. Review the timestamp, feed age, both model assessments, and consensus.
5. Enable **Automatic scanning** only after checking API costs. The app requests a new scan once per minute while the app remains active.
6. Compare signals with Pocket Option Demo manually. This app does not read the broker chart or place trades.

## Local Windows run
Install Python 3.11 or 3.12, then in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

For local secrets, create `.streamlit/secrets.toml` using the same TOML keys above. Keep that file out of Git.

## Known limitations
- External market-data prices may not match Pocket Option quotes. The app excludes the forming candle and rejects data older than 180 seconds.
- Streamlit free hosting may sleep; one-minute scans are not a guaranteed always-on service.
- A CALL/PUT consensus is not a calibrated probability or proof of a profitable strategy.
- No broker integration, account login, browser scraping, or automatic order execution is implemented.
- Test only on a Demo account. Never enter broker passwords, cookies, or account credentials in this app.
