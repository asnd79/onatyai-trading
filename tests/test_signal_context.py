import pytest
from trading_commander.signal_context import analyze_signal_context


def features(sma5=1.101, sma20=1.100, m5=0.04, m1=0.01, rng=0.5):
    return {"sma_5": sma5, "sma_20": sma20, "change_5m_pct": m5,
            "change_1m_pct": m1, "range_14_pct": rng}


def test_timeframe_alignment_and_trend_regime_are_descriptive():
    result = analyze_signal_context(features(), "CALL")
    assert result["timeframe_alignment"] == "aligned"
    assert result["directional_agreement_pct"] == 100
    assert result["market_regime"] == "directional_trend"
    assert result["is_predictive_probability"] is False


def test_mixed_timeframes_are_reported_not_blocked():
    result = analyze_signal_context(features(m1=-0.01), "CALL")
    assert result["timeframe_alignment"] == "mixed"
    assert result["available"] is True


def test_flat_market_is_classified_without_decision_gate():
    result = analyze_signal_context(features(sma5=1.1, sma20=1.1, m5=0, m1=0), "CALL")
    assert result["market_regime"] == "range_or_flat"
    assert result["available"] is True


def test_invalid_context_returns_unavailable_not_fabricated():
    result = analyze_signal_context({"sma_5": float("nan")}, "PUT")
    assert result["available"] is False
