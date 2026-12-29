"""Transparent market-data quality diagnostics; never a prediction score."""
from __future__ import annotations

from math import isfinite


def _finite_number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if isfinite(number) else None


def build_data_quality(features: dict, *, timeframe_seconds: int | None = None) -> dict:
    """Summarize freshness, sample size, continuity and validation evidence.

    A missing timeframe retains the historical 60-second default for backward
    compatibility. An explicitly supplied but invalid timeframe is not treated
    as 60 seconds: freshness is marked unknown and the scorecard degrades.
    """
    features = features if isinstance(features, dict) else {}
    if timeframe_seconds is not None:
        raw_timeframe = timeframe_seconds
        timeframe_source = "argument"
    elif "timeframe_seconds" in features:
        raw_timeframe = features.get("timeframe_seconds")
        timeframe_source = "features"
    else:
        raw_timeframe = 60
        timeframe_source = "legacy_default"

    raw_tf = _finite_number(raw_timeframe)
    timeframe_valid = (
        raw_tf is not None
        and raw_tf >= 1
        and raw_tf.is_integer()
    )
    timeframe = int(raw_tf) if timeframe_valid else 60

    age = _finite_number(features.get("feed_age_seconds"))
    raw_bars = _finite_number(features.get("completed_bars"))
    raw_gaps = _finite_number(features.get("missing_intervals"))
    bars = int(raw_bars) if raw_bars is not None and raw_bars >= 0 and raw_bars.is_integer() else 0
    gaps = int(raw_gaps) if raw_gaps is not None and raw_gaps >= 0 and raw_gaps.is_integer() else None

    freshness = (
        "STALE_OR_UNKNOWN" if not timeframe_valid and timeframe_source != "legacy_default"
        else "FRESH" if age is not None and 0 <= age <= timeframe * 1.5
        else "AGING" if age is not None and timeframe * 1.5 < age <= timeframe * 3
        else "STALE_OR_UNKNOWN"
    )
    sample = "PASS" if bars >= 30 else "INSUFFICIENT"
    continuity = "PASS" if gaps == 0 else "GAPS_OR_UNKNOWN"
    validated = features.get("data_validated") is True
    checks = {
        "freshness": freshness,
        "completed_bars": bars,
        "sample_status": sample,
        "continuity_status": continuity,
        "missing_intervals": gaps,
        "validation_status": "PASS" if validated else "NOT_VERIFIED",
        "timeframe_seconds": timeframe,
        "timeframe_status": "PASS" if timeframe_valid else (
            "LEGACY_DEFAULT" if timeframe_source == "legacy_default" else "INVALID"
        ),
    }
    passed = sum((freshness == "FRESH", sample == "PASS", continuity == "PASS", validated))
    return {
        **checks,
        "checks_passed": passed,
        "checks_total": 4,
        "status": "PASS" if passed == 4 else "DEGRADED",
        "is_predictive_score": False,
        "label": "Data quality only — not signal confidence or win probability",
    }
