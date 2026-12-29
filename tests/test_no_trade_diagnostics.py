from trading_commander.free_engine import _evaluate


class FakeSnapshot:
    def model_dump(self, mode=None):
        return {"snapshot_id": "diagnostic-test"}


def base_features(**overrides):
    values = {
        "sma_5": 1.101,
        "sma_20": 1.100,
        "change_5m_pct": 0.04,
        "rsi_14": 58,
        "change_1m_pct": 0.01,
        "range_14_pct": 0.2,
    }
    values.update(overrides)
    return values


def test_standard_call_diagnostics_report_weighted_evidence():
    result = _evaluate(FakeSnapshot(), base_features())
    diagnostics = result["diagnostics"]
    assert result["decision"] == "CALL"
    assert diagnostics["rules_version"] == "weighted-majority-v2"
    assert diagnostics["call_score"] > diagnostics["put_score"]
    assert diagnostics["signal_strength_score"] > 0
    assert "not probability" in diagnostics["scoring_method"]


def test_flat_market_reports_no_clear_directional_edge():
    result = _evaluate(FakeSnapshot(), base_features(
        sma_5=1.100,
        sma_20=1.100,
        change_5m_pct=0,
        rsi_14=50,
        change_1m_pct=0,
    ))
    diagnostics = result["diagnostics"]
    assert result["decision"] == "NO TRADE"
    assert diagnostics["call_score"] == diagnostics["put_score"]
    assert diagnostics["volatility_blocked"] is False
    assert diagnostics["failed_conditions"]


def test_volatility_applies_gradual_penalty_without_hard_block():
    result = _evaluate(FakeSnapshot(), base_features(range_14_pct=0.9))
    diagnostics = result["diagnostics"]
    assert result["decision"] == "CALL"
    assert diagnostics["volatility_blocked"] is False
    assert diagnostics["volatility_penalty"] == 0.05
    assert diagnostics["call_score"] == 5.95


def test_relaxed_test_diagnostics_use_relaxed_thresholds():
    result = _evaluate(FakeSnapshot(), base_features(
        rsi_14=50,
        change_1m_pct=-0.01,
        range_14_pct=0.9,
    ), entry_mode="relaxed_test")
    assert result["decision"] == "CALL"
    assert result["diagnostics"]["call_conditions_met"] is True
    assert result["diagnostics"]["range_limit_pct"] == 1.5
    assert result["diagnostics"]["failed_conditions"] == []


def test_relaxed_test_no_trade_reports_relaxed_band_failures():
    result = _evaluate(FakeSnapshot(), base_features(
        sma_5=1.100,
        sma_20=1.100,
        change_5m_pct=0,
        rsi_14=80,
        change_1m_pct=0,
    ), entry_mode="relaxed_test")
    assert result["decision"] == "NO TRADE"
    assert "CALL: RSI is outside the CALL band (45–75)" in result["diagnostics"]["failed_conditions"]
    assert "PUT: RSI is outside the PUT band (25–55)" in result["diagnostics"]["failed_conditions"]
