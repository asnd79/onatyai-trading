from datetime import datetime, timezone
from io import BytesIO
from urllib.error import HTTPError
import json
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


def test_catalogue_does_not_fabricate_payout_observation_time(monkeypatch):
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"symbols": [
        {"symbol": "po.EURUSD_otc", "name": "EUR/USD OTC", "broker": "pocketoption",
         "status": "LIVE", "payout": {"value": 92}}
    ]})
    rows = feed.get_pocket_option_catalogue()
    assert rows[0]["payout"] == {"value": 92}
    assert rows[0]["payout_observed_at"] is None


def test_catalogue_preserves_provider_supplied_payout_observation_time(monkeypatch):
    observed = "2026-12-29T00:00:00+00:00"
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"symbols": [
        {"symbol": "po.EURUSD_otc", "name": "EUR/USD OTC", "broker": "pocketoption",
         "status": "LIVE", "payout": {"value": 92}, "payout_observed_at": observed}
    ]})
    rows = feed.get_pocket_option_catalogue()
    assert rows[0]["payout_observed_at"] == observed


def test_catalogue_reads_payout_timestamp_from_nested_provider_quote(monkeypatch):
    observed_epoch = 1798588800
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"symbols": [
        {"symbol": "po.EURUSD_otc", "name": "EUR/USD OTC", "broker": "pocketoption",
         "status": "LIVE", "payout": {"value": 84, "active": True, "at": observed_epoch}}
    ]})
    rows = feed.get_pocket_option_catalogue()
    assert rows[0]["payout"]["value"] == 84
    assert rows[0]["payout_observed_at"] == datetime.fromtimestamp(
        observed_epoch, timezone.utc
    ).isoformat()


def test_catalogue_keeps_missing_payout_unknown_without_default(monkeypatch):
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"symbols": [
        {"symbol": "po.EURUSD_otc", "name": "EUR/USD OTC", "broker": "pocketoption",
         "status": "LIVE", "payout": None}
    ]})
    rows = feed.get_pocket_option_catalogue()
    assert rows[0]["payout"] is None
    assert rows[0]["payout_observed_at"] is None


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
    with pytest.raises(FreeFeedError, match="missing minute"):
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


def test_quota_failover_uses_secondary_only_after_http_429(monkeypatch):
    calls = []
    def fake_snapshot(key, symbol, timeframe):
        calls.append(key)
        if key == "primary":
            raise FreeFeedError("OTCFeed daily request quota exhausted (daily_quota_exceeded, HTTP 429).")
        return _snapshot_and_features_for_failover()
    monkeypatch.setattr("trading_commander.free_engine.build_otcfeed_snapshot", fake_snapshot)
    from trading_commander.free_engine import analyze_otcfeed_mode
    result = analyze_otcfeed_mode("primary", "po.EURUSD_otc", secondary_api_key="secondary")
    assert calls == ["primary", "secondary"]
    assert result["data_source_key"] == "secondary"
    assert result["provider_requests"] == 2


def test_quota_failover_does_not_run_for_http_403(monkeypatch):
    calls = []
    def fake_snapshot(key, symbol, timeframe):
        calls.append(key)
        raise FreeFeedError("OTCFeed denied this request (HTTP 403).")
    monkeypatch.setattr("trading_commander.free_engine.build_otcfeed_snapshot", fake_snapshot)
    from trading_commander.free_engine import analyze_otcfeed_mode
    with pytest.raises(FreeFeedError, match="HTTP 403"):
        analyze_otcfeed_mode("primary", "po.EURUSD_otc", secondary_api_key="secondary")
    assert calls == ["primary"]


def _snapshot_and_features_for_failover():
    from datetime import datetime, timezone
    from trading_commander.schemas import MarketSnapshot
    snap = MarketSnapshot(snapshot_id="failover-test", symbol="po.EURUSD_otc", asset_class="other",
        price=1.1, source="test", observed_at=datetime.now(timezone.utc), verified=True, is_otc=True)
    features = {"sma_5":1.2,"sma_20":1.1,"change_5m_pct":0.1,"rsi_14":60,
        "change_1m_pct":0.1,"range_14_pct":0.2,"feed_age_seconds":0}
    return snap, features


def test_quota_failover_does_not_run_for_http_429_minute_rate_limit(monkeypatch):
    calls = []
    def fake_snapshot(key, symbol, timeframe):
        calls.append(key)
        raise FreeFeedError(
            "OTCFeed per-minute rate limit reached (rate_limited, HTTP 429). Respect Retry-After."
        )

    monkeypatch.setattr("trading_commander.free_engine.build_otcfeed_snapshot", fake_snapshot)
    from trading_commander.free_engine import analyze_otcfeed_mode
    with pytest.raises(FreeFeedError, match="rate_limited"):
        analyze_otcfeed_mode("primary", "po.EURUSD_otc", secondary_api_key="secondary")
    assert calls == ["primary"]


def test_quota_failover_does_not_run_for_generic_http_429(monkeypatch):
    calls = []
    def fake_snapshot(key, symbol, timeframe):
        calls.append(key)
        raise FreeFeedError("OTCFeed returned an unclassified HTTP 429 (provider code: unknown).")

    monkeypatch.setattr("trading_commander.free_engine.build_otcfeed_snapshot", fake_snapshot)
    from trading_commander.free_engine import analyze_otcfeed_mode
    with pytest.raises(FreeFeedError, match="unclassified HTTP 429"):
        analyze_otcfeed_mode("primary", "po.EURUSD_otc", secondary_api_key="secondary")
    assert calls == ["primary"]


def test_quota_failover_does_not_run_for_unrelated_http_403(monkeypatch):
    calls = []
    def fake_snapshot(key, symbol, timeframe):
        calls.append(key)
        raise FreeFeedError("OTCFeed denied this request (HTTP 403). Invalid API key.")

    monkeypatch.setattr("trading_commander.free_engine.build_otcfeed_snapshot", fake_snapshot)
    from trading_commander.free_engine import analyze_otcfeed_mode
    with pytest.raises(FreeFeedError, match="Invalid API key"):
        analyze_otcfeed_mode("primary", "po.EURUSD_otc", secondary_api_key="secondary")
    assert calls == ["primary"]


def test_snapshot_blocks_duplicate_completed_candle_timestamps(monkeypatch):
    candles = _candles()
    candles[20]["time"] = candles[19]["time"]
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    with pytest.raises(FreeFeedError, match="duplicate completed candle timestamps"):
        feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")


def test_snapshot_gap_error_reports_symbol_and_missing_minute_count(monkeypatch):
    candles = _candles()
    candles.pop(20)
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    with pytest.raises(FreeFeedError) as error:
        feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")
    message = str(error.value)
    assert "po.EURUSD_otc" in message
    assert "1 missing minute" in message
    assert "Examples UTC:" in message
    assert "Signal blocked" in message


def test_snapshot_blocks_unaligned_minute_timestamps(monkeypatch):
    candles = _candles()
    for row in candles:
        row["time"] += 5
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    with pytest.raises(FreeFeedError, match="timestamp alignment issue"):
        feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")


def test_snapshot_blocks_future_completed_candle_history(monkeypatch):
    candles = _candles()
    for row in candles:
        row["time"] += 120
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    with pytest.raises(FreeFeedError, match="stale"):
        feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")


def test_snapshot_blocks_stale_completed_candle_history(monkeypatch):
    candles = _candles()
    for row in candles:
        row["time"] -= 600
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    with pytest.raises(FreeFeedError, match="stale"):
        feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")



def test_secondary_key_diagnostic_reports_candle_continuity(monkeypatch):
    candles = _candles()[-30:]
    candles.pop(12)
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    result = feed.test_otcfeed_api_key("secondary-test-key", "po.EURUSD_otc")
    assert result["authenticated"] is True
    assert result["continuity_valid"] is False
    assert result["discontinuities"] == 1
    assert result["missing_minutes"] == 1
    assert result["duplicate_timestamps"] == 0


def test_secondary_key_diagnostic_passes_contiguous_sample(monkeypatch):
    candles = _candles()[-30:]
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    result = feed.test_otcfeed_api_key("secondary-test-key", "po.EURUSD_otc")
    assert result["authenticated"] is True
    assert result["continuity_valid"] is True
    assert result["missing_minutes"] == 0
    assert result["ohlc_valid"] is True


@pytest.mark.parametrize("field", ["open", "high", "low", "close"])
def test_snapshot_rejects_boolean_ohlc_values(monkeypatch, field):
    candles = _candles()
    candles[-1][field] = True
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    with pytest.raises(FreeFeedError, match="boolean OHLC"):
        feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")


def test_snapshot_observation_time_is_completed_candle_close_not_open(monkeypatch):
    candles = _candles()
    expected_close = datetime.fromtimestamp(candles[-1]["time"] + 60, timezone.utc)
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    snapshot, features = feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")
    assert snapshot.observed_at == expected_close
    assert features["observed_at_utc"] == expected_close.isoformat()
    assert features["completed_candle_closes"][-1] == {
        "observed_at": expected_close.isoformat(),
        "close": candles[-1]["close"],
    }


@pytest.mark.parametrize("bad_timestamp", [True, 1798416000.5])
def test_snapshot_rejects_boolean_or_fractional_timestamps(monkeypatch, bad_timestamp):
    candles = _candles()
    candles[-1]["time"] = bad_timestamp
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    with pytest.raises(FreeFeedError, match="timestamp"):
        feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")


def test_snapshot_blocks_one_minute_feed_older_than_90_seconds(monkeypatch):
    candles = _candles()
    for row in candles:
        row["time"] -= 120
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    with pytest.raises(FreeFeedError, match="stale"):
        feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")


def test_snapshot_uses_fresh_contiguous_suffix_after_older_gap(monkeypatch):
    candles = _candles()
    candles.pop(4)  # Leave 35 genuinely consecutive completed candles after the gap.
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    snapshot, features = feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")
    assert snapshot.is_otc is True
    assert features["completed_bars"] == 35
    assert features["discarded_pre_gap_bars"] == 4
    assert features["missing_intervals"] == 0
    assert len(features["completed_candle_closes"]) == 35


def test_snapshot_still_blocks_when_contiguous_suffix_is_too_short(monkeypatch):
    candles = _candles()
    candles.pop(35)  # Only four consecutive completed candles remain after this gap.
    monkeypatch.setattr(feed, "_get_json", lambda *a, **k: {"ok": True, "candles": candles})
    with pytest.raises(FreeFeedError, match="latest continuous segment has 4 completed candles"):
        feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")


@pytest.mark.parametrize("provider_code, expected_marker", [
    ("daily_quota_exceeded", "daily_quota_exceeded"),
    ("rate_limited", "rate_limited"),
])
def test_get_json_preserves_documented_http_429_code(monkeypatch, provider_code, expected_marker):
    body = json.dumps({
        "ok": False,
        "code": provider_code,
        "error": "request limit reached",
    }).encode("utf-8")

    def raise_rate_limit(*args, **kwargs):
        raise HTTPError(
            "https://otcfeed.com/v1/candles",
            429,
            "Too Many Requests",
            {},
            BytesIO(body),
        )

    monkeypatch.setattr(feed, "urlopen", raise_rate_limit)
    with pytest.raises(FreeFeedError, match=expected_marker):
        feed._get_json("/v1/candles", "test-key", {"symbol": "po.EURUSD_otc"})


def test_snapshot_requests_larger_history_buffer_to_survive_recent_gaps(monkeypatch):
    calls = []
    candles = _candles()
    def fake_get_json(path, api_key="", params=None):
        calls.append((path, api_key, params))
        return {"ok": True, "candles": candles}
    monkeypatch.setattr(feed, "_get_json", fake_get_json)
    _, features = feed.build_otcfeed_snapshot("test-key", "po.EURUSD_otc")
    assert features["completed_bars"] == 40
    assert calls == [(
        "/v1/candles", "test-key",
        {"symbol": "po.EURUSD_otc", "tf": "1m", "limit": 200},
    )]



def test_wilder_rsi_returns_100_for_only_rising_closes():
    assert feed._wilder_rsi([float(i) for i in range(20)]) == 100.0


def test_wilder_rsi_returns_zero_for_only_falling_closes():
    assert feed._wilder_rsi([float(20 - i) for i in range(20)]) == 0.0


def test_wilder_rsi_returns_neutral_for_flat_closes():
    assert feed._wilder_rsi([1.25] * 20) == 50.0


def test_wilder_rsi_uses_rma_smoothing_after_initial_period():
    closes = [100.0 + i for i in range(15)] + [113.0, 112.0, 111.0, 110.0, 109.0, 108.0]
    value = feed._wilder_rsi(closes)
    assert value == pytest.approx(64.1050, abs=0.01)


def test_wilder_rsi_rejects_insufficient_history():
    with pytest.raises(ValueError, match=r"period \+ 1"):
        feed._wilder_rsi([1.0] * 14)
