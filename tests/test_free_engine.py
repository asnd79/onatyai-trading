from trading_commander.free_engine import analyze_free_mode

class FakeSnapshot:
    def model_dump(self, mode=None): return {"snapshot_id":"test"}

def test_standard_returns_no_trade_when_indicators_are_flat_or_unaligned(monkeypatch):
    f={"sma_5":10,"sma_20":10,"change_5m_pct":0,"rsi_14":50,"change_1m_pct":0,"range_14_pct":0.2}
    monkeypatch.setattr("trading_commander.free_engine.build_free_snapshot",lambda symbol:(FakeSnapshot(),f))
    assert analyze_free_mode("EUR/USD")["decision"] == "NO TRADE"

def test_call_on_bullish_setup(monkeypatch):
    f={"sma_5":1.101,"sma_20":1.100,"change_5m_pct":0.04,"rsi_14":58,"change_1m_pct":0.01,"range_14_pct":0.2}
    monkeypatch.setattr("trading_commander.free_engine.build_free_snapshot",lambda symbol:(FakeSnapshot(),f))
    assert analyze_free_mode("EUR/USD")["decision"]=="CALL"

def test_standard_uses_volatility_penalty_instead_of_hard_block(monkeypatch):
    f={"sma_5":1.101,"sma_20":1.100,"change_5m_pct":0.04,"rsi_14":58,"change_1m_pct":0.01,"range_14_pct":1.2}
    monkeypatch.setattr("trading_commander.free_engine.build_free_snapshot",lambda symbol:(FakeSnapshot(),f))
    result = analyze_free_mode("EUR/USD")
    assert result["decision"] == "CALL"
    assert result["diagnostics"]["volatility_penalty"] > 0


from datetime import datetime, timezone
from trading_commander.free_market_data import stale_feed_message

def test_weekend_forex_stale_message_explains_market_closure():
    now = datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc)  # Sunday
    message = stale_feed_message("EUR/USD", 159403, now)
    assert "closed for the weekend" in message
    assert "No signal" in message

def test_crypto_stale_message_does_not_claim_weekend_market_closure():
    now = datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc)
    message = stale_feed_message("BTC/USD", 159403, now)
    assert "stale" in message
    assert "closed for the weekend" not in message


from datetime import datetime, timezone
from trading_commander.free_market_data import (
    stale_feed_message, _validated_snapshot, BINANCE_SYMBOLS
)

def test_weekend_forex_stale_message_explains_market_closure():
    now = datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc)
    message = stale_feed_message("EUR/USD", 159403, now)
    assert "closed for the weekend" in message
    assert "No signal" in message

def test_crypto_stale_message_does_not_claim_weekend_market_closure():
    now = datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc)
    message = stale_feed_message("BTC/USD", 159403, now)
    assert "stale" in message
    assert "closed for the weekend" not in message

def test_binance_mapping_uses_usdt_spot_pairs():
    assert BINANCE_SYMBOLS == {"BTC/USD": "BTCUSDT", "ETH/USD": "ETHUSDT"}

def test_snapshot_rejects_stale_crypto_bars():
    now = datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc)
    bars = [
        {"time": datetime(2026, 12, 27, 17, 50, tzinfo=timezone.utc), "open": 100.0,
         "high": 101.0, "low": 99.0, "close": 100.0}
        for _ in range(30)
    ]
    import pytest
    from trading_commander.free_market_data import FreeFeedError
    with pytest.raises(FreeFeedError, match="stale"):
        _validated_snapshot("BTC/USD", bars, "test", "BTCUSDT", now)

def test_snapshot_marks_usdt_quote_basis():
    now = datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc)
    bars = [
        {"time": now.replace(second=0, microsecond=0) - __import__("datetime").timedelta(minutes=30-i),
         "open": 100.0+i, "high": 101.0+i, "low": 99.0+i, "close": 100.0+i}
        for i in range(30)
    ]
    _, features = _validated_snapshot("BTC/USD", bars, "Binance public Spot API", "BTCUSDT", now)
    assert "USDT" in features["quote_basis"]


def test_crypto_feed_falls_back_after_binance_451(monkeypatch):
    from datetime import timedelta
    import trading_commander.free_market_data as md
    now=datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc)
    bars=[
        {"time":now-timedelta(seconds=60*(30-i)), "open":100+i, "high":101+i, "low":99+i, "close":100+i}
        for i in range(30)
    ]
    def blocked(symbol, clock):
        raise md.FreeFeedError("Binance unavailable: HTTP Error 451")
    monkeypatch.setattr(md, "_binance_bars", blocked)
    monkeypatch.setattr(md, "_coinbase_bars", lambda symbol, clock:(bars, "BTC-USD"))
    result, pair, provider=md._crypto_bars("BTC/USD", now)
    assert provider=="Coinbase"
    assert pair=="BTC-USD"
    assert len(result)==30

def test_crypto_feed_tries_kraken_if_binance_and_coinbase_fail(monkeypatch):
    from datetime import timedelta
    import trading_commander.free_market_data as md
    now=datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc)
    bars=[
        {"time":now-timedelta(seconds=60*(30-i)), "open":100+i, "high":101+i, "low":99+i, "close":100+i}
        for i in range(30)
    ]
    def unavailable(symbol, clock):
        raise md.FreeFeedError("provider unavailable")
    monkeypatch.setattr(md, "_binance_bars", unavailable)
    monkeypatch.setattr(md, "_coinbase_bars", unavailable)
    monkeypatch.setattr(md, "_kraken_bars", lambda symbol, clock:(bars, "XBTUSD"))
    _, pair, provider=md._crypto_bars("BTC/USD", now)
    assert provider=="Kraken"
    assert pair=="XBTUSD"


def test_relaxed_test_mode_widens_rsi_and_allows_tiny_counter_move(monkeypatch):
    from trading_commander.free_engine import analyze_otcfeed_mode

    class Snapshot:
        def model_dump(self, mode=None):
            return {"snapshot_id": "test"}

    features = {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": 0.03,
        "rsi_14": 50, "change_1m_pct": -0.01, "range_14_pct": 0.9,
    }
    monkeypatch.setattr(
        "trading_commander.free_engine.build_otcfeed_snapshot",
        lambda key, symbol, timeframe: (Snapshot(), features),
    )
    result = analyze_otcfeed_mode("test-key", "po.AUDCAD_otc", entry_mode="relaxed_test")
    assert result["decision"] == "CALL"
    assert result["entry_mode"] == "relaxed_test"


def test_auto_entry_policy_is_pinned_to_standard():
    from trading_commander.free_engine import AUTO_ENTRY_MODE
    assert AUTO_ENTRY_MODE == "standard"


def test_standard_mode_remains_strict_and_unchanged(monkeypatch):
    from trading_commander.free_engine import analyze_otcfeed_mode

    class Snapshot:
        def model_dump(self, mode=None):
            return {"snapshot_id": "test"}

    features = {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": 0.03,
        "rsi_14": 50, "change_1m_pct": -0.01, "range_14_pct": 0.9,
    }
    monkeypatch.setattr(
        "trading_commander.free_engine.build_otcfeed_snapshot",
        lambda key, symbol, timeframe: (Snapshot(), features),
    )
    result = analyze_otcfeed_mode("test-key", "po.AUDCAD_otc")
    assert result["decision"] == "CALL"
    assert result["entry_mode"] == "standard"
    assert result["diagnostics"]["rules_version"] == "weighted-majority-v2"


def test_relaxed_test_mode_blocks_flat_indicators_instead_of_forcing_direction(monkeypatch):
    from trading_commander.free_engine import analyze_otcfeed_mode

    class Snapshot:
        def model_dump(self, mode=None):
            return {"snapshot_id": "test"}

    # Flat indicators and volatility above the Relaxed filter must be blocked.
    features = {
        "sma_5": 1.100, "sma_20": 1.100, "change_5m_pct": 0.0,
        "rsi_14": 50, "change_1m_pct": 0.0, "range_14_pct": 2.0,
    }
    monkeypatch.setattr(
        "trading_commander.free_engine.build_otcfeed_snapshot",
        lambda key, symbol, timeframe: (Snapshot(), features),
    )
    result = analyze_otcfeed_mode("test-key", "po.AUDCAD_otc", entry_mode="relaxed_test")
    assert result["decision"] == "NO TRADE"
    assert "volatility filter blocked" in result["reason"]


def test_relaxed_test_mode_selects_put_on_bearish_majority(monkeypatch):
    from trading_commander.free_engine import analyze_otcfeed_mode

    class Snapshot:
        def model_dump(self, mode=None):
            return {"snapshot_id": "test"}

    features = {
        "sma_5": 1.099, "sma_20": 1.100, "change_5m_pct": -0.03,
        "rsi_14": 45, "change_1m_pct": -0.01, "range_14_pct": 0.4,
    }
    monkeypatch.setattr(
        "trading_commander.free_engine.build_otcfeed_snapshot",
        lambda key, symbol, timeframe: (Snapshot(), features),
    )
    result = analyze_otcfeed_mode("test-key", "po.AUDCAD_otc", entry_mode="relaxed_test")
    assert result["decision"] == "PUT"



def test_standard_put_requires_bearish_alignment(monkeypatch):
    from trading_commander.free_engine import analyze_otcfeed_mode

    class Snapshot:
        def model_dump(self, mode=None):
            return {"snapshot_id": "test"}

    features = {
        "sma_5": 1.099, "sma_20": 1.100, "change_5m_pct": -0.03,
        "rsi_14": 42, "change_1m_pct": -0.01, "range_14_pct": 0.3,
    }
    monkeypatch.setattr(
        "trading_commander.free_engine.build_otcfeed_snapshot",
        lambda key, symbol, timeframe: (Snapshot(), features),
    )
    assert analyze_otcfeed_mode("test-key", "po.AUDCAD_otc")["decision"] == "PUT"


def test_relaxed_profile_still_blocks_excessive_volatility(monkeypatch):
    from trading_commander.free_engine import analyze_otcfeed_mode

    class Snapshot:
        def model_dump(self, mode=None):
            return {"snapshot_id": "test"}

    features = {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": 0.03,
        "rsi_14": 55, "change_1m_pct": 0.01, "range_14_pct": 1.51,
    }
    monkeypatch.setattr(
        "trading_commander.free_engine.build_otcfeed_snapshot",
        lambda key, symbol, timeframe: (Snapshot(), features),
    )
    result = analyze_otcfeed_mode("test-key", "po.AUDCAD_otc", entry_mode="relaxed_test")
    assert result["decision"] == "NO TRADE"
    assert "volatility filter blocked" in result["reason"]


def test_relaxed_profile_allows_aligned_setup_inside_volatility_limit(monkeypatch):
    from trading_commander.free_engine import analyze_otcfeed_mode

    class Snapshot:
        def model_dump(self, mode=None):
            return {"snapshot_id": "test"}

    features = {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": 0.03,
        "rsi_14": 50, "change_1m_pct": -0.01, "range_14_pct": 0.9,
    }
    monkeypatch.setattr(
        "trading_commander.free_engine.build_otcfeed_snapshot",
        lambda key, symbol, timeframe: (Snapshot(), features),
    )
    result = analyze_otcfeed_mode("test-key", "po.AUDCAD_otc", entry_mode="relaxed_test")
    assert result["decision"] == "CALL"



def test_relaxed_profile_blocks_flat_conflicting_indicators_at_low_volatility(monkeypatch):
    from trading_commander.free_engine import analyze_otcfeed_mode

    class Snapshot:
        def model_dump(self, mode=None):
            return {"snapshot_id": "test"}

    features = {
        "sma_5": 1.100, "sma_20": 1.100, "change_5m_pct": 0.0,
        "rsi_14": 50, "change_1m_pct": 0.0, "range_14_pct": 0.2,
    }
    monkeypatch.setattr(
        "trading_commander.free_engine.build_otcfeed_snapshot",
        lambda key, symbol, timeframe: (Snapshot(), features),
    )
    result = analyze_otcfeed_mode("test-key", "po.AUDCAD_otc", entry_mode="relaxed_test")
    assert result["decision"] == "NO TRADE"
    assert "not aligned" in result["reason"]


# A 50-case regression matrix: malformed numeric inputs must never become a directional signal.
import math
import pytest
from trading_commander.free_engine import _evaluate
from trading_commander.free_market_data import FreeFeedError


class _SignalSnapshot:
    def model_dump(self, mode=None):
        return {"snapshot_id": "signal-validation-test"}


def _valid_signal_features():
    return {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": 0.04,
        "rsi_14": 58.0, "change_1m_pct": 0.01, "range_14_pct": 0.2,
    }


@pytest.mark.parametrize("field", [
    "sma_5", "sma_20", "change_5m_pct",
    "rsi_14", "change_1m_pct", "range_14_pct",
])
@pytest.mark.parametrize("bad", [
    None, True, False, "1.0", float("nan"), float("inf"), float("-inf"), object(),
])
def test_signal_engine_blocks_non_numeric_or_non_finite_features(field, bad):
    features = _valid_signal_features()
    features[field] = bad
    with pytest.raises(FreeFeedError, match="Signal feature validation failed"):
        _evaluate(_SignalSnapshot(), features)


@pytest.mark.parametrize("bad_rsi", [-0.0001, 100.0001])
def test_signal_engine_blocks_rsi_outside_mathematical_bounds(bad_rsi):
    features = _valid_signal_features()
    features["rsi_14"] = bad_rsi
    with pytest.raises(FreeFeedError, match="RSI must be between"):
        _evaluate(_SignalSnapshot(), features)


def test_weighted_standard_emits_call_with_partial_indicator_alignment():
    result = _evaluate(_SignalSnapshot(), {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": 0.0,
        "rsi_14": 55, "change_1m_pct": -0.01, "range_14_pct": 0.3,
    })
    assert result["decision"] == "CALL"
    assert result["diagnostics"]["rules_version"] == "weighted-majority-v2"


def test_weighted_standard_emits_put_with_partial_indicator_alignment():
    result = _evaluate(_SignalSnapshot(), {
        "sma_5": 1.099, "sma_20": 1.100, "change_5m_pct": 0.0,
        "rsi_14": 45, "change_1m_pct": 0.01, "range_14_pct": 0.3,
    })
    assert result["decision"] == "PUT"


def test_weighted_standard_does_not_block_signal_at_old_volatility_ceiling():
    result = _evaluate(_SignalSnapshot(), {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": 0.04,
        "rsi_14": 58, "change_1m_pct": 0.01, "range_14_pct": 1.8,
    })
    assert result["decision"] == "CALL"
    assert result["diagnostics"]["volatility_penalty"] > 0


def test_weighted_standard_keeps_flat_market_as_no_trade():
    result = _evaluate(_SignalSnapshot(), {
        "sma_5": 1.100, "sma_20": 1.100, "change_5m_pct": 0.0,
        "rsi_14": 50, "change_1m_pct": 0.0, "range_14_pct": 0.2,
    })
    assert result["decision"] == "NO TRADE"


def test_weighted_standard_does_not_claim_score_is_probability():
    result = _evaluate(_SignalSnapshot(), _valid_signal_features())
    assert result["diagnostics"]["scoring_method"] == "weighted evidence with partial credit for small counter-moves; not probability"
    assert "not win probabilities" in result["reason"]


def test_confirmed_primary_quota_uses_secondary_directly(monkeypatch):
    from trading_commander.free_engine import analyze_otcfeed_mode

    calls = []
    class Snapshot:
        def model_dump(self, mode=None):
            return {"snapshot_id": "secondary-only-test"}

    features = {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": 0.04,
        "rsi_14": 58.0, "change_1m_pct": 0.01, "range_14_pct": 0.2,
    }
    def fake_build(key, symbol, timeframe):
        calls.append(key)
        return Snapshot(), features

    monkeypatch.setattr("trading_commander.free_engine.build_otcfeed_snapshot", fake_build)
    result = analyze_otcfeed_mode(
        "primary", "po.EURUSD_otc", secondary_api_key="secondary",
        primary_quota_exhausted=True,
    )
    assert calls == ["secondary"]
    assert result["data_source_key"] == "secondary"
    assert result["provider_requests"] == 1


def test_confirmed_primary_quota_does_not_retry_primary_when_secondary_fails(monkeypatch):
    from trading_commander.free_engine import analyze_otcfeed_mode
    calls = []
    def fake_build(key, symbol, timeframe):
        calls.append(key)
        raise FreeFeedError("OTCFeed candle continuity failure: latest continuous segment has 18 completed candles (minimum 30)")
    monkeypatch.setattr("trading_commander.free_engine.build_otcfeed_snapshot", fake_build)
    with pytest.raises(FreeFeedError, match="Secondary key attempt failed.*candle continuity failure"):
        analyze_otcfeed_mode(
            "primary", "po.EURUSD_otc", secondary_api_key="secondary",
            primary_quota_exhausted=True,
        )
    assert calls == ["secondary"]


def test_balanced_standard_keeps_call_when_counter_momentum_is_small():
    result = _evaluate(_SignalSnapshot(), {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": -0.02,
        "rsi_14": 55, "change_1m_pct": -0.01, "range_14_pct": 0.3,
    })
    assert result["decision"] == "CALL"
    assert result["diagnostics"]["signal_policy"] == "balanced-small-counter-move-v1"
    assert result["diagnostics"]["call_components"]["momentum_5m"] == 0.5
    assert result["diagnostics"]["call_components"]["movement_1m"] == 0.25


def test_balanced_standard_keeps_put_when_counter_momentum_is_small():
    result = _evaluate(_SignalSnapshot(), {
        "sma_5": 1.099, "sma_20": 1.100, "change_5m_pct": 0.02,
        "rsi_14": 45, "change_1m_pct": 0.01, "range_14_pct": 0.3,
    })
    assert result["decision"] == "PUT"


def test_balanced_standard_does_not_override_strong_conflicting_momentum():
    result = _evaluate(_SignalSnapshot(), {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": -0.08,
        "rsi_14": 55, "change_1m_pct": -0.03, "range_14_pct": 0.3,
    })
    assert result["decision"] == "NO TRADE"


def test_standard_blocks_call_when_strong_five_minute_momentum_is_bearish():
    result = _evaluate(_SignalSnapshot(), {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": -0.08,
        "rsi_14": 70, "change_1m_pct": 0.03, "range_14_pct": 0.2,
    })
    assert result["decision"] == "NO TRADE"
    assert result["diagnostics"]["strong_direction_conflict"] is True


def test_standard_blocks_put_when_strong_five_minute_momentum_is_bullish():
    result = _evaluate(_SignalSnapshot(), {
        "sma_5": 1.099, "sma_20": 1.100, "change_5m_pct": 0.08,
        "rsi_14": 30, "change_1m_pct": -0.03, "range_14_pct": 0.2,
    })
    assert result["decision"] == "NO TRADE"
    assert result["diagnostics"]["strong_direction_conflict"] is True



# Regression coverage for the current Standard weighted-evidence contract.
@pytest.mark.parametrize(
    "features, expected",
    [
        # Strong opposing five-minute momentum must never be overridden by RSI
        # or a favourable one-minute candle.
        ({"sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": -0.031,
          "rsi_14": 70, "change_1m_pct": 0.03, "range_14_pct": 0.2}, "NO TRADE"),
        ({"sma_5": 1.099, "sma_20": 1.100, "change_5m_pct": 0.031,
          "rsi_14": 30, "change_1m_pct": -0.03, "range_14_pct": 0.2}, "NO TRADE"),
        # A small counter-move at the documented tolerance remains partial
        # evidence, not a full directional veto.
        ({"sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": -0.03,
          "rsi_14": 55, "change_1m_pct": -0.02, "range_14_pct": 0.2}, "CALL"),
        ({"sma_5": 1.099, "sma_20": 1.100, "change_5m_pct": 0.03,
          "rsi_14": 45, "change_1m_pct": 0.02, "range_14_pct": 0.2}, "PUT"),
        # Flat directional evidence must not be promoted into a trade.
        ({"sma_5": 1.100, "sma_20": 1.100, "change_5m_pct": 0.0,
          "rsi_14": 50, "change_1m_pct": 0.0, "range_14_pct": 0.2}, "NO TRADE"),
    ],
)
def test_standard_signal_regression_matrix(features, expected):
    result = _evaluate(_SignalSnapshot(), features, "standard")
    assert result["decision"] == expected
    assert result["diagnostics"]["rules_version"] == "weighted-majority-v2"


def test_standard_signal_reports_direction_conflict_as_a_specific_reason():
    result = _evaluate(_SignalSnapshot(), {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": -0.10,
        "rsi_14": 72, "change_1m_pct": 0.04, "range_14_pct": 0.2,
    })
    assert result["decision"] == "NO TRADE"
    assert result["diagnostics"]["strong_direction_conflict"] is True
    assert "Strong trend/momentum conflict" in result["diagnostics"]["failed_conditions"][0]
