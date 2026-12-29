import math

import pytest

from trading_commander.data_quality import build_data_quality


def test_data_quality_passes_only_with_fresh_complete_validated_data():
    result = build_data_quality({
        "feed_age_seconds": 35, "completed_bars": 100,
        "missing_intervals": 0, "data_validated": True,
        "timeframe_seconds": 60,
    })
    assert result["status"] == "PASS"
    assert result["checks_passed"] == 4
    assert result["is_predictive_score"] is False


def test_data_quality_degrades_stale_or_incomplete_data():
    result = build_data_quality({
        "feed_age_seconds": 181, "completed_bars": 12,
        "missing_intervals": 2, "data_validated": False,
    })
    assert result["status"] == "DEGRADED"
    assert result["freshness"] == "STALE_OR_UNKNOWN"
    assert result["sample_status"] == "INSUFFICIENT"
    assert result["continuity_status"] == "GAPS_OR_UNKNOWN"


def test_data_quality_handles_missing_or_malformed_metadata_fail_closed():
    result = build_data_quality({})
    assert result["status"] == "DEGRADED"
    assert result["validation_status"] == "NOT_VERIFIED"
    assert result["continuity_status"] == "GAPS_OR_UNKNOWN"


@pytest.mark.parametrize("bad", [True, False, float("nan"), float("inf"), -1, "bad"])
def test_invalid_feed_age_fails_closed(bad):
    result = build_data_quality({
        "feed_age_seconds": bad, "completed_bars": 100,
        "missing_intervals": 0, "data_validated": True,
    })
    assert result["freshness"] == "STALE_OR_UNKNOWN"
    assert result["status"] == "DEGRADED"


def test_timeframe_controls_freshness_thresholds():
    result = build_data_quality({
        "feed_age_seconds": 100, "completed_bars": 100,
        "missing_intervals": 0, "data_validated": True,
        "timeframe_seconds": 300,
    })
    assert result["freshness"] == "FRESH"
    assert result["timeframe_seconds"] == 300
