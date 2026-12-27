from trading_commander.free_market_data import build_free_snapshot
from trading_commander.otcharts_feed import build_otcharts_snapshot
from trading_commander.otcfeed import build_otcfeed_snapshot


def _evaluate(snapshot, features: dict) -> dict:
    """Evaluate the existing entry rules and report failures by direction."""
    checks = {
        "trend_bullish": features["sma_5"] > features["sma_20"],
        "momentum_5m_bullish": features["change_5m_pct"] > 0,
        "rsi_bullish_band": 52 <= features["rsi_14"] <= 68,
        "last_candle_bullish": features["change_1m_pct"] > 0,
        "trend_bearish": features["sma_5"] < features["sma_20"],
        "momentum_5m_bearish": features["change_5m_pct"] < 0,
        "rsi_bearish_band": 32 <= features["rsi_14"] <= 48,
        "last_candle_bearish": features["change_1m_pct"] < 0,
        "volatility_within_limit": features["range_14_pct"] <= 0.8,
    }
    call_keys = ("trend_bullish", "momentum_5m_bullish", "rsi_bullish_band", "last_candle_bullish")
    put_keys = ("trend_bearish", "momentum_5m_bearish", "rsi_bearish_band", "last_candle_bearish")
    labels = {
        "trend_bullish": "SMA5 is not above SMA20",
        "momentum_5m_bullish": "5-minute momentum is not positive",
        "rsi_bullish_band": "RSI is outside the CALL band (52–68)",
        "last_candle_bullish": "Latest 1-minute candle is not positive",
        "trend_bearish": "SMA5 is not below SMA20",
        "momentum_5m_bearish": "5-minute momentum is not negative",
        "rsi_bearish_band": "RSI is outside the PUT band (32–48)",
        "last_candle_bearish": "Latest 1-minute candle is not negative",
    }
    bullish = all(checks[key] for key in call_keys)
    bearish = all(checks[key] for key in put_keys)
    call_failed = [labels[key] for key in call_keys if not checks[key]]
    put_failed = [labels[key] for key in put_keys if not checks[key]]
    volatility_blocked = not checks["volatility_within_limit"]

    if volatility_blocked:
        decision, reason = "NO TRADE", "Short-term range is unusually wide; volatility filter blocked the signal."
    elif bullish:
        decision, reason = "CALL", "SMA5>SMA20, positive 5-minute momentum, RSI bullish band, and latest candle positive."
    elif bearish:
        decision, reason = "PUT", "SMA5<SMA20, negative 5-minute momentum, RSI bearish band, and latest candle negative."
    else:
        decision, reason = "NO TRADE", "The technical rules do not show a sufficiently aligned setup."

    failed = []
    if volatility_blocked:
        failed.append("14-candle range exceeds the 0.8% volatility limit")
    if decision == "NO TRADE" and not volatility_blocked:
        failed.extend([f"CALL: {item}" for item in call_failed])
        failed.extend([f"PUT: {item}" for item in put_failed])

    return {
        "snapshot": snapshot.model_dump(mode="json"),
        "features": features,
        "decision": decision,
        "reason": reason,
        "diagnostics": {
            "checks": checks,
            "failed_conditions": failed,
            "call_failed_conditions": call_failed,
            "put_failed_conditions": put_failed,
            "call_conditions_met": bullish,
            "put_conditions_met": bearish,
            "volatility_blocked": volatility_blocked,
            "rules_version": "v2-diagnostics-same-entry-rules",
        },
        "engine": "Deterministic technical rules (not ChatGPT/Claude)",
    }


def analyze_free_mode(symbol: str) -> dict:
    snapshot, features = build_free_snapshot(symbol)
    return _evaluate(snapshot, features)


def analyze_otcharts_mode(api_key: str, symbol: str, timeframe: int = 60) -> dict:
    snapshot, features = build_otcharts_snapshot(api_key, symbol, timeframe)
    return _evaluate(snapshot, features)


def analyze_otcfeed_mode(api_key: str, symbol: str) -> dict:
    snapshot, features = build_otcfeed_snapshot(api_key, symbol, "1m")
    return _evaluate(snapshot, features)
