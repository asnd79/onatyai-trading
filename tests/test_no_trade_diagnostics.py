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


def test_standard_call_diagnostics_report_all_call_conditions_passed():
    result = _evaluate(FakeSnapshot(), base_features())
    assert result["decision"] == "CALL"
    assert result["diagnostics"]["call_conditions_met"] is True
    assert result["diagnostics"]["failed_conditions"] == []


def test_no_trade_diagnostics_explain_misaligned_standard_conditions():
    result = _evaluate(FakeSnapshot(), base_features(
        sma_5=1.100,
        sma_20=1.100,
        change_5m_pct=0,
        rsi_14=50,
        change_1m_pct=0,
    ))
    diagnostics = result["diagnostics"]
    assert result["decision"] == "NO TRADE"
    assert "CALL: SMA5 is not above SMA20" in diagnostics["failed_conditions"]
    assert "CALL: RSI is outside the CALL band (52–68)" in diagnostics["failed_conditions"]
    assert "PUT: RSI is outside the PUT band (32–48)" in diagnostics["failed_conditions"]
    assert diagnostics["volatility_blocked"] is False


def test_volatility_diagnostic_identifies_blocker_without_changing_signal_rules():
    result = _evaluate(FakeSnapshot(), base_features(range_14_pct=0.9))
    assert result["decision"] == "NO TRADE"
    assert result["diagnostics"]["volatility_blocked"] is True
    assert result["diagnostics"]["range_limit_pct"] == 0.8
    assert result["diagnostics"]["failed_conditions"] == [
        "14-bar range 0.900% exceeds the 0.80% limit"
    ]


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
