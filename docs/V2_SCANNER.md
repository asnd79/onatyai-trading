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
