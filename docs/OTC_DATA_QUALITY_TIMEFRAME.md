# OTC data-quality timeframe validation

## Change (2026-12-29)

`build_data_quality` retains the historical 60-second timeframe only when no timeframe is supplied, preserving existing callers. If the caller explicitly supplies a malformed timeframe (boolean, non-finite, non-positive, fractional, or non-numeric), the scorecard now marks timeframe status `INVALID`, freshness `STALE_OR_UNKNOWN`, and overall quality `DEGRADED`.

This prevents malformed timeframe metadata from being silently interpreted as a one-minute chart and receiving an incorrectly favorable freshness classification.

## Interpretation

- `timeframe_status=PASS`: explicit valid positive integer timeframe.
- `timeframe_status=LEGACY_DEFAULT`: timeframe omitted; compatibility default of 60 seconds used.
- `timeframe_status=INVALID`: explicitly invalid timeframe; freshness cannot pass.
- This scorecard describes feed quality only. It is not signal confidence, a win probability, or evidence of profitability.

## Verification

Regression tests cover valid timeframes, missing legacy metadata, invalid values in both the feature payload and explicit function argument, and preservation of the previous 60-second default when omitted.
