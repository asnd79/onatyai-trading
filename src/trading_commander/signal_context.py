"""Descriptive signal context derived only from already-fetched candle features."""
from __future__ import annotations

from math import isfinite


def analyze_signal_context(features: dict, decision: str) -> dict:
    """Describe timeframe agreement and market regime; never gates or changes a signal."""
    names = ("sma_5", "sma_20", "change_5m_pct", "change_1m_pct", "range_14_pct")
    values = {}
    for name in names:
        try:
            value = float(features[name])
            if not isfinite(value):
                raise ValueError
            values[name] = value
        except (KeyError, TypeError, ValueError, OverflowError):
            return {"available": False, "reason": "Required context features are unavailable."}

    sma_gap_pct = (values["sma_5"] - values["sma_20"]) / values["sma_20"] * 100 if values["sma_20"] > 0 else 0.0
    signs = {
        "trend": 1 if values["sma_5"] > values["sma_20"] else -1 if values["sma_5"] < values["sma_20"] else 0,
        "momentum_5m": 1 if values["change_5m_pct"] > 0 else -1 if values["change_5m_pct"] < 0 else 0,
        "movement_1m": 1 if values["change_1m_pct"] > 0 else -1 if values["change_1m_pct"] < 0 else 0,
    }
    target = 1 if decision == "CALL" else -1 if decision == "PUT" else 0
    directional = [value for value in signs.values() if value]
    aligned = sum(value == target for value in directional) if target else 0
    agreement = round(aligned / len(directional) * 100, 1) if directional else 0.0
    if signs["momentum_5m"] and signs["movement_1m"] and signs["momentum_5m"] == signs["movement_1m"]:
        timeframe_alignment = "aligned"
    elif signs["momentum_5m"] == 0 or signs["movement_1m"] == 0:
        timeframe_alignment = "partial_or_flat"
    else:
        timeframe_alignment = "mixed"

    abs_momentum = abs(values["change_5m_pct"])
    trend_agreement = signs["trend"] != 0 and signs["trend"] == signs["momentum_5m"]
    if abs_momentum < 0.01 and abs(sma_gap_pct) < 0.01:
        regime = "range_or_flat"
    elif trend_agreement and abs_momentum >= 0.02:
        regime = "directional_trend"
    elif abs_momentum < 0.02:
        regime = "weak_movement"
    else:
        regime = "mixed_or_transition"

    volatility = values["range_14_pct"]
    volatility_state = "elevated" if volatility >= 1.5 else "moderate" if volatility >= 0.8 else "contained"
    return {
        "available": True,
        "timeframe_alignment": timeframe_alignment,
        "directional_agreement_pct": agreement,
        "directional_inputs": len(directional),
        "aligned_inputs": aligned,
        "market_regime": regime,
        "volatility_state": volatility_state,
        "sma_gap_pct": round(sma_gap_pct, 5),
        "change_5m_pct": values["change_5m_pct"],
        "change_1m_pct": values["change_1m_pct"],
        "is_predictive_probability": False,
    }
