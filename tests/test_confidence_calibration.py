from trading_commander.performance import confidence_calibration_summary


def test_confidence_calibration_uses_closed_decisions_and_saved_entry_index():
    trades = [
        {"status": "CLOSED", "outcome": "WIN", "signal_confidence_index": 82, "pnl": 9.2, "stake": 10},
        {"status": "CLOSED", "outcome": "LOSS", "signal_confidence_index": 84, "pnl": -10, "stake": 10},
        {"status": "OPEN", "outcome": "PENDING", "signal_confidence_index": 88, "pnl": 0, "stake": 10},
        {"status": "CLOSED", "outcome": "TIE", "signal_confidence_index": 88, "pnl": 0, "stake": 10},
        {"status": "CLOSED", "outcome": "WIN", "pnl": 9.2, "stake": 10},
    ]
    result = confidence_calibration_summary(trades)
    high = next(row for row in result["rows"] if row["confidence_band"] == "80–89")
    assert high["closed_decisions"] == 2
    assert high["wins"] == 1 and high["losses"] == 1
    assert high["win_rate_pct"] == 50
    assert result["scored_closed_decisions"] == 2
    assert result["unscored_closed_decisions"] == 1
