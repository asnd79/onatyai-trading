import pytest
from trading_commander.signal_confidence import signal_confidence_index


def row(symbol="po.EURUSD_otc", decision="CALL", score=80, margin=2.0, penalty=0.2):
    return {
        "symbol": symbol, "decision": decision,
        "diagnostics": {"signal_strength_score": score, "score_margin": margin,
                        "volatility_penalty": penalty, "rules_version": "weighted-majority-v2"},
        "data_quality": {"status": "PASS"},
    }


def test_confidence_is_an_index_not_probability_and_does_not_gate():
    result = signal_confidence_index(row(), [])
    assert 0 <= result["index"] <= 100
    assert result["label"] == "technical_only"
    assert result["is_probability"] is False


def test_history_is_ignored_until_minimum_same_pair_direction_sample():
    trades = [{"status": "CLOSED", "outcome": "WIN", "symbol": "po.EURUSD_otc", "decision": "CALL"}] * 19
    result = signal_confidence_index(row(), trades)
    assert result["label"] == "technical_only"
    assert result["historical_closed"] == 19


def test_history_uses_only_closed_same_pair_and_direction_results():
    trades = (
        [{"status": "CLOSED", "outcome": "WIN", "symbol": "po.EURUSD_otc", "decision": "CALL"}] * 16
        + [{"status": "CLOSED", "outcome": "LOSS", "symbol": "po.EURUSD_otc", "decision": "CALL"}] * 4
        + [{"status": "CLOSED", "outcome": "LOSS", "symbol": "po.EURUSD_otc", "decision": "PUT"}] * 20
        + [{"status": "OPEN", "outcome": "PENDING", "symbol": "po.EURUSD_otc", "decision": "CALL"}] * 10
    )
    result = signal_confidence_index(row(), trades)
    assert result["label"] == "history_supported"
    assert result["historical_closed"] == 20
    assert result["historical_wins"] == 16
    assert result["historical_losses"] == 4
    assert result["is_probability"] is False


def test_no_trade_has_no_confidence_index():
    result = signal_confidence_index(row(decision="NO TRADE"), [])
    assert result["index"] is None
    assert result["label"] == "not_applicable"


def test_invalid_diagnostics_are_reported_not_fabricated():
    item = row()
    item["diagnostics"]["signal_strength_score"] = float("nan")
    result = signal_confidence_index(item, [])
    assert result["index"] is None
    assert result["label"] == "unavailable"
