# AI Trading Commander V2 — bounded OTC scanner

## What is added
- A separate, user-triggered scanner alongside the existing single-asset manual analysis.
- Both modes call the same deterministic `analyze_otcfeed_mode` engine.
- The scanner accepts at most five unique Pocket Option OTC symbols per run, deduplicates selections, and records per-symbol blocked/no-data states without silently treating them as signals.
- The UI displays the last scan in the current Streamlit session only. It does not claim a measured win rate.

## Why this is not an always-on scanner yet
The current OTCFeed free-tier limits documented in this repository are five distinct pairs per UTC day, 50 requests per day, and no live stream. A loop that polls every minute would exhaust limits and may cause the provider to reject requests. Therefore V2 starts with a single manual scan. Continuous monitoring requires a verified provider plan with streaming or adequate polling quota, plus a persistent worker and notification delivery.

## Safety
- No Pocket Option login, cookies, browser automation, or order execution.
- No background polling, retry loop, or automatic trade placement.
- Third-party prices can differ from Pocket Option's displayed OTC quotes.
- Validate every observation on Pocket Option Demo. Experimental signals have no established predictive performance.

## Signal journal and measurement
- CALL/PUT signals are recorded in the active Streamlit session; NO TRADE decisions are not counted as trade signals.
- The user manually records WIN, LOSS, TIE, or UNVERIFIED after checking the corresponding Pocket Option Demo outcome.
- The displayed win rate is calculated only from manually confirmed WIN and LOSS outcomes. Ties, pending and unverified entries are excluded.
- The journal is session-only in this version. Export the CSV regularly; no permanent database or cross-session persistence is claimed.
- A win rate is not displayed as meaningful until there are decided outcomes, and even then it is a historical sample, not a forecast.

## Data freshness
- The current feed adapter rejects candles older than 180 seconds. This is intentionally conservative: if the provider returns delayed free-tier data, the engine must block the signal rather than silently relax the freshness threshold.
- OTCFeed public plan pages and API documentation currently describe free-tier delivery differently in places. Verify actual timestamps and the account plan before treating any feed as live.
- OTCFeed lists Starter at $19/month with a live stream and all symbols; no paid plan is assumed or purchased by this project.