# AI Trading Commander — 15-step reliability and release backlog

This is an engineering backlog, not a promise of profitability. All work remains restricted to Pocket Option OTC data and virtual paper trading. No broker login, live order execution, Martingale, or provider quota bypass is permitted.

| # | Improvement | Acceptance evidence | Status |
|---:|---|---|---|
| 1 | Reject NaN/infinite/boolean balances and payout inputs | Unit tests prove invalid values fail closed | Merged in PR #29 |
| 2 | Validate settlement quotes and persisted trade numbers | Regression tests prove invalid prices cannot settle a trade | Merged in PR #29 |
| 3 | Make the AUTO request-budget display match the actual code limit | UI shows the 15-request app guard and separates provider plan limits | Merged in PR #29 |
| 4 | Add duplicate/out-of-order candle and boundary timestamp test matrix | Mocked provider tests cover duplicates, gaps, future and stale bars | Merged in PR #30 |
| 5 | Make provider request accounting explicit for every success/failover/error path | Scanner tests assert exact request counts for primary and secondary outcomes | Merged in PR #31 |
| 6 | Add a structured, secret-safe provider error taxonomy | Tests prove auth, plan, quota, timeout and malformed-data errors remain distinct | Merged in PR #32 |
| 7 | Add a data-quality scorecard per scan | Freshness, completed bars, continuity and validation; explicitly not predictive | Implemented in PR #33 |
| 8 | Capture exact payout quote/source/time on each virtual entry | Trade preserves payout provenance; payout value remains fixed at entry | Implemented in PR #33 |
| 9 | Verify expiry/settlement timing against broker demo evidence | No reliable broker-side timing evidence currently available | Blocked on evidence |
| 10 | Make trade opening and settlement idempotent under repeated reruns | Snapshot deduplication and CLOSED-state settlement regression tests | Existing guard strengthened in PR #33 |
| 11 | Add versioned paper-account state migration | Legacy account structures migrate without data loss; invalid/future states fail closed | Implemented in PR #35 |
| 12 | Add durable paper journal export/import validation | Round-trip CSV schema and duplicate-ID tests | Planned |
| 13 | Expand risk tests for simultaneous open exposure and daily drawdown boundaries | Tests cover 3-open cap, daily stop, loss streak, and settlement while paused | Expanded in PR #33 |
| 14 | Add out-of-sample walk-forward evaluation | Requires sufficient licensed timestamped OTC history; no fabricated results | Blocked on data |
| 15 | Add release smoke checks and visible build/data-source status | Deployment health, commit/version, provider connectivity and paper-only state | Planned |

## Release gates

- Every code change requires focused regression tests and successful GitHub Actions before merge.
- GitHub merge/CI does not prove Streamlit deployment; verify deployment and running UI separately.
- OTCFeed is a third-party provider; quote parity and expiry settlement must be measured against Pocket Option Demo.
- Never advertise win rate or profitability without reproducible out-of-sample evidence.
