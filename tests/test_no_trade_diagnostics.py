from trading_commander.free_engine import _evaluate


class FakeSnapshot:
    def model_dump(self, mode=None):
        return {"snapshot_id": "diagnostic-test"}


def features(**overrides):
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


def test_call_diagnostics_show_all_entry_checks_passed():
    result = _evaluate(FakeSnapshot(), features())
    assert result["decision"] == "CALL"
    assert result["diagnostics"]["call_conditions_met"] is True
    assert result["diagnostics"]["failed_conditions"] == []


def test_no_trade_diagnostics_explain_misaligned_conditions():
    result = _evaluate(FakeSnapshot(), features(
        sma_5=1.100,
        sma_20=1.100,
        change_5m_pct=0,
        rsi_14=50,
        change_1m_pct=0,
    ))
    assert result["decision"] == "NO TRADE"
    assert "CALL: SMA5 is not above SMA20" in result["diagnostics"]["failed_conditions"]
    assert "CALL: RSI is outside the CALL band (52–68)" in result["diagnostics"]["failed_conditions"]
    assert "PUT: RSI is outside the PUT band (32–48)" in result["diagnostics"]["failed_conditions"]
    assert result["diagnostics"]["volatility_blocked"] is False


def test_volatility_diagnostic_identifies_blocker_even_when_call_setup_exists():
    result = _evaluate(FakeSnapshot(), features(range_14_pct=0.9))
    assert result["decision"] == "NO TRADE"
    assert result["diagnostics"]["volatility_blocked"] is True
    assert result["diagnostics"]["failed_conditions"] == [
        "14-candle range exceeds the 0.8% volatility limit"
    ]


def test_put_diagnostics_confirm_bearish_setup():
    result = _evaluate(FakeSnapshot(), features(
        sma_5=1.099,
        sma_20=1.100,
        change_5m_pct=-0.04,
        rsi_14=42,
        change_1m_pct=-0.01,
    ))
    assert result["decision"] == "PUT"
    assert result["diagnostics"]["put_conditions_met"] is True
