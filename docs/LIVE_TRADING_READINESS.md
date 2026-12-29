# Live-trading readiness gate

## Current decision

**LIVE EXECUTION IS NOT IMPLEMENTED OR APPROVED.** This repository is a research and paper-trading application. Do not add a switch that implies real execution is available.

The current app:
- obtains OTC candles from OTCFeed, a third-party data provider;
- creates technical CALL / PUT / NO TRADE decisions;
- simulates virtual trades in Streamlit session state;
- does not authenticate to Pocket Option or submit broker orders;
- does not provide durable, broker-reconciled trade records.

A successful unit-test run or a high paper win rate does not satisfy this gate.

## Broker integration gate

A live adapter may be implemented only after all of the following are obtained and reviewed:

1. Written confirmation from Pocket Option that the specific automation/integration method is authorized for this account and jurisdiction.
2. Official, documented order-entry and account/quote interfaces supplied or explicitly endorsed by the broker. Do not reverse-engineer private WebSocket endpoints, automate browser clicks, scrape session cookies, or request/store the user's broker password.
3. Documented semantics for order acceptance, rejection, expiry, payout, cancellation, duplicate requests, and reconciliation.
4. A least-privilege credential mechanism with secrets stored outside source control, redaction in logs, rotation, and revocation.
5. Broker-side demo execution available for end-to-end integration tests.

If no supported and authorized interface is available, this project remains a signal/research tool. Do not use an unofficial client as a substitute.

## Market-data and execution parity gate

OTCFeed data is not the broker's executable quote stream. Before considering live execution:
- obtain broker-authorized demo quotes for the exact instrument and expiry;
- compare timestamps, price precision, candle boundaries, payout, and expiry settlement;
- measure quote divergence and request-to-accept latency;
- reject stale, discontinuous, future-dated, malformed, or genuinely mismatched data;
- never synthesize missing candles or infer an execution price from a third-party feed;
- use the broker's confirmed fill/acceptance record as the sole source of truth for an order.

## Implemented quote-comparison component

`src/trading_commander/price_sync.py` provides a pure OHLC comparison function for two independently captured quotes. It validates positive, internally consistent OHLC values and timezone-aware timestamps. It normalizes only a harmless `po.` symbol prefix; a genuinely different instrument remains blocked.

The comparison now uses two bands rather than demanding exact parity:
- **Warning band:** differences remain eligible for a signal, but apply a modest confidence penalty (0.15 for one warning; 0.25 when both price and time are in warning bands).
- **Hard limit:** only a breach of the configured price or timestamp limit blocks eligibility.
- Timestamp defaults: 3 seconds warning and 10 seconds hard limit.
- Price limits remain instrument/feed-specific caller settings in quote-price units; they must be calibrated from authorized demo observations and must not be guessed or widened simply to increase signal count.

This component reports per-field absolute price differences and does not modify prices, estimate broker fills, fetch Pocket Option quotes, or prove executable-price parity. The current app does not yet wire this component to an authorized Pocket Option quote source; integration remains blocked until that source is supplied and approved. A confidence penalty is a quality adjustment, not a calibrated probability of winning.

## Strategy validation gate

Before any live pilot:
- freeze and version the strategy, parameters, and signal-generation code;
- use a time-ordered, untouched out-of-sample dataset; prevent look-ahead and data leakage;
- include every eligible signal, rejected order, tie, expiry, and provider outage in the audit log;
- test per-symbol and pooled performance at the actual observed payout for each trade;
- report sample size, win rate, 95% Wilson interval, expectancy, profit factor, maximum drawdown, and consecutive losses;
- account for quote divergence, latency, rejected orders, and payout changes;
- require at least 500 out-of-sample demo settlements across the intended instruments, with a pre-registered acceptance rule: the lower 95% confidence bound on win rate must exceed the observed break-even win rate by at least 2 percentage points, and expectancy must remain positive after execution effects;
- repeat validation after any strategy, feed, payout, or execution change.

These thresholds are a minimum engineering release gate, not a promise of profitability.

## Execution safety gate

A future live adapter must be disabled by default and fail closed. It must provide:
- explicit per-session live arming plus a second confirmation for each new live session;
- an independent kill switch that prevents new orders immediately;
- hard limits for stake, open positions, daily loss, consecutive losses, and daily order count, enforced server-side rather than only in the UI;
- fixed-fraction sizing only; no Martingale, loss chasing, or automatic stake escalation;
- unique client order IDs and idempotency protection;
- order state machine: NEW -> SUBMITTED -> ACCEPTED / REJECTED -> SETTLED / CANCELLED / UNKNOWN;
- safe handling of timeouts: reconcile order status before any retry; never blindly resubmit an unknown order;
- durable append-only audit records with UTC timestamps, strategy version, input snapshot hash, decision, quote, payout, request/response IDs, accepted stake, expiry, settlement, and P/L;
- startup reconciliation of all unresolved orders before enabling new entries;
- automatic lockout on any mismatch between local and broker account/order state;
- alerting and an operator-visible incident log.

## Rollout sequence

1. Research and paper mode only (current).
2. Broker-authorized demo adapter and end-to-end tests.
3. Long-running demo soak test and reconciliation review.
4. Independent strategy and security review.
5. If all gates pass, a manually approved, tightly capped live pilot; no unattended scale-up.
6. Continuous monitoring and immediate rollback/kill switch on anomalies.

## Current release checklist

- [x] Paper simulator and risk controls exist.
- [x] App explicitly states it does not place broker orders.
- [ ] Written broker authorization for a documented integration.
- [ ] Official broker API/interface documentation and credentials.
- [ ] Broker demo adapter and contract tests.
- [ ] Durable order ledger and reconciliation.
- [ ] Broker quote/payout/expiry parity validation.
- [ ] 500+ untouched out-of-sample demo settlements meeting the acceptance rule.
- [ ] Security and operational review.
- [ ] Explicit approval of a capped live pilot.

**Until every unchecked item is evidenced and reviewed, live trading must remain unavailable.**
