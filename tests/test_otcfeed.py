from datetime import datetime, timezone
import pytest

import trading_commander.otcfeed as feed
from trading_commander.free_market_data import FreeFeedError


def _candles():
    now = int(datetime.now(timezone.utc).timestamp())
    last_open = (now // 60) * 60 - 60
    return [
        {
            "time": last_open - (39 - i) * 60,
            "open": 1.10 + i * 0.0001,
            "high": 1.101 + i * 0.0001,
            "low": 1.099 + i * 0.0001,
            "close": 1.1005 + i * 0.0001,
            "complete": True,
        }
        for i in range(40)
    ]


def test_catalogue_filters_pocket_option_otc_only(monkeypatch):
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"symbols": [
        {"symbol": "po.EURUSD_otc", "name": "EUR/USD OTC", "broker": "pocketoption", "status": "LIVE"},
        {"symbol": "fx.EURUSD", "name": "EUR/USD", "broker": "pocketoption", "status": "open"},
        {"symbol": "EURUSD_otc", "name": "EUR/USD OTC", "broker": "quotex", "status": "open"},
        {"symbol": "po.GBPUSD_otc", "name": "GBP/USD OTC", "broker": "pocketoption", "status": "closed"},
    ]})
    rows = feed.get_pocket_option_catalogue()
    assert [row["symbol"] for row in rows] == ["po.EURUSD_otc"]


def test_snapshot_builds_verified_pocket_option_otc_features(monkeypatch):
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {
        "ok": True, "candles": _candles(), "payout": {"value": 85}
    })
    snapshot, features = feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")
    assert snapshot.is_otc is True
    assert snapshot.symbol == "po.EURUSD_otc"
    assert "OTCFeed" in snapshot.source
    assert features["venue"] == "pocketoption_otc"
    assert features["completed_bars"] == 40
    assert features["payout"] == 85
    assert 0 <= features["feed_age_seconds"] < 60


def test_snapshot_blocks_forming_or_insufficient_candles(monkeypatch):
    candles = _candles()
    for row in candles[-12:]:
        row["complete"] = False
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    with pytest.raises(FreeFeedError, match="fewer than 30 completed"):
        feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")


def test_snapshot_blocks_missing_minutes(monkeypatch):
    candles = _candles()
    candles.pop(20)
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    with pytest.raises(FreeFeedError, match="missing minutes"):
        feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")


def test_snapshot_rejects_non_pocket_option_symbols():
    with pytest.raises(FreeFeedError, match="Only Pocket Option OTC"):
        feed.build_otcfeed_snapshot("test-key", "EURUSD_otc")


def test_snapshot_requires_api_key():
    with pytest.raises(FreeFeedError, match="API key is missing"):
        feed.build_otcfeed_snapshot("", "po.EURUSD_otc")



def test_secondary_key_diagnostic_uses_single_read_only_candle_request(monkeypatch):
    calls = []
    def fake_get_json(path, api_key="", params=None):
        calls.append((path, api_key, params))
        return {"ok": True, "candles": [
            {"time": 1798416000, "open": 1.1, "high": 1.2, "low": 1.0, "close": 1.15, "complete": True}
        ]}
    monkeypatch.setattr(feed, "_get_json", fake_get_json)
    result = feed.test_otcfeed_api_key("secondary-test-key", "po.EURUSD_otc")
    assert result["authenticated"] is True
    assert result["completed_candles"] == 1
    assert calls == [("/v1/candles", "secondary-test-key", {"symbol": "po.EURUSD_otc", "tf": "1m", "limit": 30})]


def test_secondary_key_diagnostic_rejects_missing_key():
    with pytest.raises(FreeFeedError, match="Secondary OTCFeed API key is missing"):
        feed.test_otcfeed_api_key("", "po.EURUSD_otc")


def test_secondary_key_diagnostic_rejects_non_pocket_option_symbol():
    with pytest.raises(FreeFeedError, match="Only Pocket Option OTC"):
        feed.test_otcfeed_api_key("secondary-test-key", "EURUSD_otc")
