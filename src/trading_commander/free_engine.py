from trading_commander.free_market_data import build_free_snapshot
from trading_commander.otcharts_feed import build_otcharts_snapshot
from trading_commander.otcfeed import build_otcfeed_snapshot


def _evaluate(snapshot, features: dict) -> dict:
    bullish = features["sma_5"] > features["sma_20"] and features["change_5m_pct"] > 0 and 52 <= features["rsi_14"] <= 68 and features["change_1m_pct"] > 0
    bearish = features["sma_5"] < features["sma_20"] and features["change_5m_pct"] < 0 and 32 <= features["rsi_14"] <= 48 and features["change_1m_pct"] < 0
    if features["range_14_pct"] > 0.8:
        decision, reason = "NO TRADE", "Short-term range is unusually wide; volatility filter blocked the signal."
    elif bullish:
        decision, reason = "CALL", "SMA5>SMA20, positive 5-minute momentum, RSI bullish band, and latest candle positive."
    elif bearish:
        decision, reason = "PUT", "SMA5<SMA20, negative 5-minute momentum, RSI bearish band, and latest candle negative."
    else:
        decision, reason = "NO TRADE", "The technical rules do not show a sufficiently aligned setup."
    return {
        "snapshot": snapshot.model_dump(mode="json"),
        "features": features,
        "decision": decision,
        "reason": reason,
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
