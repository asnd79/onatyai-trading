# AI Trading Commander — 15-step reliability and release backlog

This is an engineering backlog, not a promise of profitability. All work remains restricted to Pocket Option OTC data and virtual paper trading. No broker login, live order execution, Martingale, or provider quota bypass is permitted.

| # | Improvement | Acceptance evidence | Status |
|---:|---|---|---|
| 1 | Reject NaN/infinite/boolean balances and payout inputs | Unit tests prove invalid values fail closed | Merged in PR #29 |
| 2 | Validate settlement quotes and persisted trade numbers | Regression tests prove invalid prices cannot settle a trade | In PR #29 |
| 3 | Make the AUTO request-budget display match the actual code limit | UI shows the 15-request app guard and separates provider plan limits | In PR #29 |
| 4 | Add duplicate/out-of-order candle and boundary timestamp test matrix | Mocked provider tests cover duplicates, gaps, future and stale bars | Merged in PR #30 |
| 5 | Make provider request accounting explicit for every success/failover/error path | Scanner tests assert exact request counts for primary and secondary outcomes | Merged in PR #31 |
| 6 | Add a structured, secret-safe provider error taxonomy | Tests prove auth, plan, quota, timeout and malformed-data errors remain distinct | In PR #32 |
| 7 | Add a data-quality scorecard per scan | UI reports freshness, completed bars, continuity and validation status; no synthetic score presented as predictive | Planned |
| 8 | Capture the exact payout quote and its source/time on every virtual entry | Trade records preserve quote provenance and settlement uses that recorded payout | Planned |
| 9 | Add expiry/settlement timing verification for the selected OTC contract | Verified provider/broker demo observations establish timing; otherwise settlement remains labelled approximate | Blocked on evidence |
| 10 | Make trade opening and settlement idempotent under repeated Streamlit reruns | Repeated-cycle tests prove no duplicate entry or double settlement | Planned |
| 11 | Add versioned paper-account state migration | Old session/account structures load safely with backward-compatibility tests | Planned |
| 12 | Add durable, user-controlled paper journal export/import validation | Round-trip tests cover CSV schema, invalid rows and duplicate IDs | Planned |
| 13 | Expand risk tests for simultaneous open exposure and daily drawdown boundaries | Tests prove the 3-open, 3% daily-loss, 3-loss-streak and 0.25–1% rules | Planned |
| 14 | Add out-of-sample, walk-forward evaluation using timestamped historical OTC data | Reproducible dataset, no look-ahead leakage, per-symbol and per-payout confidence intervals | Blocked on sufficient licensed data |
| 15 | Add release smoke checks and visible build/data-source status | Deployment health, commit/version, provider connectivity and paper-only state are verified separately | Planned |

## Release gates

- Every code change must have focused regression tests and a successful GitHub Actions run before merge.
- GitHub merge/CI does not prove that Streamlit has deployed. Verify deployment and the running UI separately.
- OTCFeed is a third-party data provider; quote parity and expiry settlement must be measured against Pocket Option Demo.
- Do not advertise a win rate or profitability claim without sufficient, reproducible out-of-sample evidence.
