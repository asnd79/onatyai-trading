import math

import pytest

from trading_commander.data_quality import build_data_quality


def valid_features(**overrides):
    values = {
        "feed_age_seconds": 35,
        "completed_bars": 100,
        "missing_intervals": 0,
        "data_validated": True,
        "timeframe_seconds": 60,
    }
    values.update(overrides)
    return values


def test_data_quality_passes_only_with_fresh_complete_validated_data():
    result = build_data_quality(valid_features())
    assert result["status"] == "PASS"
    assert result["checks_passed"] == 4
    assert result["is_predictive_score"] is False
    assert result["timeframe_status"] == "PASS"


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
    assert result["timeframe_status"] == "LEGACY_DEFAULT"


@pytest.mark.parametrize("bad", [True, False, float("nan"), float("inf"), -1, "bad"])
def test_invalid_feed_age_fails_closed(bad):
    result = build_data_quality(valid_features(feed_age_seconds=bad))
    assert result["freshness"] == "STALE_OR_UNKNOWN"
    assert result["status"] == "DEGRADED"


def test_timeframe_controls_freshness_thresholds():
    result = build_data_quality(valid_features(
        feed_age_seconds=100, timeframe_seconds=300,
    ))
    assert result["freshness"] == "FRESH"
    assert result["timeframe_seconds"] == 300


@pytest.mark.parametrize("bad", [True, False, 0, -60, 1.5, float("nan"), float("inf"), "bad"])
def test_invalid_explicit_timeframe_never_falls_back_to_one_minute_freshness(bad):
    result = build_data_quality(valid_features(
        feed_age_seconds=10, timeframe_seconds=bad,
    ))
    assert result["freshness"] == "STALE_OR_UNKNOWN"
    assert result["timeframe_status"] == "INVALID"
    assert result["status"] == "DEGRADED"


@pytest.mark.parametrize("bad", [True, 0, -1, 2.5, "unknown"])
def test_invalid_timeframe_argument_fails_closed_even_when_features_have_valid_timeframe(bad):
    result = build_data_quality(
        valid_features(feed_age_seconds=10),
        timeframe_seconds=bad,
    )
    assert result["freshness"] == "STALE_OR_UNKNOWN"
    assert result["timeframe_status"] == "INVALID"
    assert result["status"] == "DEGRADED"


def test_omitted_timeframe_preserves_legacy_sixty_second_default():
    result = build_data_quality({
        "feed_age_seconds": 30,
        "completed_bars": 100,
        "missing_intervals": 0,
        "data_validated": True,
    })
    assert result["status"] == "PASS"
    assert result["timeframe_seconds"] == 60
    assert result["timeframe_status"] == "LEGACY_DEFAULT"
