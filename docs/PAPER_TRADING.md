# Automated Paper Trading (OTC only)

This feature simulates trades locally in the Streamlit session. It never logs in to Pocket Option, never submits broker orders, and never uses broker credentials.

## Safety rules
- Only symbols beginning with `po.` and ending in `_otc` are eligible.
- Only deterministic engine CALL/PUT signals open a virtual trade. NO TRADE, blocked data, and provider errors are ignored.
- One virtual entry per unique completed candle; entries settle only against a later completed candle.
- Initial virtual balance defaults to USD 1,000 and can be reset. It is not a deposit or real account balance.
- Adaptive risk uses a conservative 0.25%-1.0% of virtual balance per trade, with no martingale or loss-chasing.
- Maximum 3 concurrent virtual trades, daily virtual drawdown stop at 3%, and pause after 3 consecutive losses.
- Win P/L assumes a configurable 80% payout; actual Pocket Option payout varies. The app labels simulated results accordingly.
- Session state is temporary. Export records before closing the browser; persistence is not implied.
- OTCFeed free-plan quotas and Streamlit session availability limit automation. The feature must stop rather than retry on quota/provider errors.

## Interpretation
Paper outcomes are based on OTCFeed completed-candle closes, not Pocket Option execution quotes. They are not a verified broker win rate and do not establish profitability.
