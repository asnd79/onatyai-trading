from trading_commander.data_quality import build_data_quality


def test_data_quality_passes_only_with_fresh_complete_validated_data():
    result = build_data_quality({
        "feed_age_seconds": 35, "completed_bars": 100,
        "missing_intervals": 0, "data_validated": True,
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
