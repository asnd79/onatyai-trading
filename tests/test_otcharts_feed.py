from datetime import datetime, timezone
import pytest

import trading_commander.otcharts_feed as feed
from trading_commander.free_market_data import FreeFeedError


def _candles():
    now = int(datetime.now(timezone.utc).timestamp())
    # OTCharts Pocket Option OTC timestamps are two hours ahead of UTC.
    end = now - 120 + 2 * 60 * 60
    return [
        {
            "time": end - (29 - i) * 60,
            "open": 1.10 + i * 0.0001,
            "high": 1.101 + i * 0.0001,
            "low": 1.099 + i * 0.0001,
            "close": 1.1005 + i * 0.0001,
        }
        for i in range(30)
    ]


def test_catalogue_uses_pocket_option_otc_venue(monkeypatch):
    seen = {}
    def fake(path, key, params=None):
        seen.update(path=path, params=params)
        return {"symbols": [{"symbol": "EURUSD_otc", "name": "EUR/USD OTC", "isOtc": True}]}
    monkeypatch.setattr(feed, "_get_json", fake)
    rows = feed.get_pocket_option_catalogue("test-key")
    assert seen == {"path": "/v1/symbols", "params": {"venue": "otc"}}
    assert rows[0]["symbol"] == "EURUSD_otc"
    assert rows[0]["is_otc"] is True


def test_snapshot_builds_otc_features_and_marks_source(monkeypatch):
    monkeypatch.setattr(feed, "_get_json", lambda *args, **kwargs: {
        "candles": _candles(), "gaps": {"runs": 0, "missingBars": 0}
    })
    snapshot, features = feed.build_otcharts_snapshot("test-key", "EURUSD_otc")
    assert snapshot.is_otc is True
    assert "OTCharts" in snapshot.source
    assert features["venue"] == "otc"
    assert features["is_otc"] is True
    assert features["completed_bars"] == 30
    assert features["feed_age_seconds"] <= 180


def test_snapshot_blocks_candle_gaps(monkeypatch):
    monkeypatch.setattr(feed, "_get_json", lambda *args, **kwargs: {
        "candles": _candles(), "gaps": {"runs": 1, "missingBars": 2}
    })
    with pytest.raises(FreeFeedError, match="contains gaps"):
        feed.build_otcharts_snapshot("test-key", "EURUSD_otc")


def test_snapshot_blocks_insufficient_history(monkeypatch):
    monkeypatch.setattr(feed, "_get_json", lambda *args, **kwargs: {
        "candles": _candles()[:20], "gaps": {"runs": 0, "missingBars": 0}
    })
    with pytest.raises(FreeFeedError, match="fewer than 30"):
        feed.build_otcharts_snapshot("test-key", "EURUSD_otc")


def test_missing_api_key_is_rejected_before_request():
    with pytest.raises(FreeFeedError, match="API key is missing"):
        feed.get_pocket_option_catalogue("")
