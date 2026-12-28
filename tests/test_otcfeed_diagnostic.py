import pytest

import trading_commander.otcfeed as feed
from trading_commander.free_market_data import FreeFeedError


def _install_response(monkeypatch, candle):
    monkeypatch.setattr(
        feed,
        "_get_json",
        lambda *args, **kwargs: {"ok": True, "candles": [candle]},
    )


def test_secondary_diagnostic_reports_latest_valid_completed_timestamp(monkeypatch):
    _install_response(monkeypatch, {
        "time": 1798416000,
        "open": 1.1,
        "high": 1.2,
        "low": 1.0,
        "close": 1.15,
        "complete": True,
    })

    result = feed.test_otcfeed_api_key("secondary-test-key", "po.EURUSD_otc")

    assert result["authenticated"] is True
    assert result["completed_candles"] == 1
    assert result["latest_completed_utc"].endswith("+00:00")


@pytest.mark.parametrize("candle", [
    {"complete": True},
    {"time": None, "complete": True},
    {"time": "not-a-timestamp", "complete": True},
])
def test_secondary_diagnostic_rejects_missing_or_malformed_timestamp(monkeypatch, candle):
    _install_response(monkeypatch, candle)

    with pytest.raises(FreeFeedError, match="invalid timestamp"):
        feed.test_otcfeed_api_key("secondary-test-key", "po.EURUSD_otc")


def test_secondary_diagnostic_rejects_out_of_range_timestamp(monkeypatch):
    _install_response(monkeypatch, {"time": 10**100, "complete": True})

    with pytest.raises(FreeFeedError, match="out-of-range candle timestamp"):
        feed.test_otcfeed_api_key("secondary-test-key", "po.EURUSD_otc")
