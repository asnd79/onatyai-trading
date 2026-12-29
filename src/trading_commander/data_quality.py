"""Transparent market-data quality diagnostics; never a prediction score."""
from __future__ import annotations

from datetime import datetime, timezone


def build_data_quality(features: dict, *, timeframe_seconds: int = 60) -> dict:
    """Summarize freshness, sample size, continuity and validation evidence."""
    features = features if isinstance(features, dict) else {}
    try:
        age = float(features.get("feed_age_seconds"))
    except (TypeError, ValueError, OverflowError):
        age = float("inf")
    try:
        bars = int(features.get("completed_bars", 0))
    except (TypeError, ValueError, OverflowError):
        bars = 0
    try:
        gaps = int(features.get("missing_intervals", 0))
    except (TypeError, ValueError, OverflowError):
        gaps = 1
    freshness = "FRESH" if 0 <= age <= 90 else "AGING" if 90 < age <= 180 else "STALE_OR_UNKNOWN"
    sample = "PASS" if bars >= 30 else "INSUFFICIENT"
    continuity = "PASS" if gaps == 0 else "GAPS_OR_UNKNOWN"
    validated = features.get("data_validated") is True
    checks = {
        "freshness": freshness,
        "completed_bars": bars,
        "sample_status": sample,
        "continuity_status": continuity,
        "validation_status": "PASS" if validated else "NOT_VERIFIED",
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
