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
    """Summarize freshness, sample size, continuity and validation evidence."""
    features = features if isinstance(features, dict) else {}
    timeframe = _finite_number(timeframe_seconds if timeframe_seconds is not None else features.get("timeframe_seconds", 60))
    timeframe = int(timeframe) if timeframe is not None and timeframe >= 1 and timeframe.is_integer() else 60
    age = _finite_number(features.get("feed_age_seconds"))
    raw_bars = _finite_number(features.get("completed_bars"))
    raw_gaps = _finite_number(features.get("missing_intervals"))
    bars = int(raw_bars) if raw_bars is not None and raw_bars >= 0 and raw_bars.is_integer() else 0
    gaps = int(raw_gaps) if raw_gaps is not None and raw_gaps >= 0 and raw_gaps.is_integer() else None
    freshness = (
        "FRESH" if age is not None and 0 <= age <= timeframe * 1.5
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
