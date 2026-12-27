from trading_commander.free_market_data import build_free_snapshot
from trading_commander.otcharts_feed import build_otcharts_snapshot
from trading_commander.otcfeed import build_otcfeed_snapshot


def _evaluate(snapshot, features: dict, entry_mode: str = "standard") -> dict:
    if entry_mode not in {"standard", "relaxed_test"}:
        raise ValueError("Unknown entry mode.")

    if entry_mode == "relaxed_test":
        # Experimental profile: preserve trend + 5m momentum agreement,
        # widen RSI bands, tolerate a very small 1m counter-move, and
        # modestly widen the volatility ceiling.
        bullish = (
            features["sma_5"] > features["sma_20"]
            and features["change_5m_pct"] > 0
            and 48 <= features["rsi_14"] <= 72
            and features["change_1m_pct"] >= -0.02
        )
        bearish = (
            features["sma_5"] < features["sma_20"]
            and features["change_5m_pct"] < 0
            and 28 <= features["rsi_14"] <= 52
            and features["change_1m_pct"] <= 0.02
        )
        max_range_pct = 1.2
        profile_label = "Relaxed Entry TEST"
    else:
        bullish = features["sma_5"] > features["sma_20"] and features["change_5m_pct"] > 0 and 52 <= features["rsi_14"] <= 68 and features["change_1m_pct"] > 0
        bearish = features["sma_5"] < features["sma_20"] and features["change_5m_pct"] < 0 and 32 <= features["rsi_14"] <= 48 and features["change_1m_pct"] < 0
        max_range_pct = 0.8
        profile_label = "Standard"
    if features["range_14_pct"] > max_range_pct:
        decision, reason = "NO TRADE", f"Short-term range exceeds the {profile_label} volatility limit ({max_range_pct}%)."
    elif bullish:
        decision, reason = "CALL", f"{profile_label}: bullish SMA alignment, positive 5-minute momentum, RSI in range, and no strong 1-minute opposition."
    elif bearish:
        decision, reason = "PUT", f"{profile_label}: bearish SMA alignment, negative 5-minute momentum, RSI in range, and no strong 1-minute opposition."
    else:
        decision, reason = "NO TRADE", f"{profile_label}: trend, momentum, and RSI conditions are not sufficiently aligned."
    return {
        "snapshot": snapshot.model_dump(mode="json"),
        "features": features,
        "decision": decision,
        "reason": reason,
        "entry_mode": entry_mode,
        "engine": "Deterministic technical rules (not ChatGPT/Claude)",
    }


def analyze_free_mode(symbol: str) -> dict:
    snapshot, features = build_free_snapshot(symbol)
    return _evaluate(snapshot, features)


def analyze_otcharts_mode(api_key: str, symbol: str, timeframe: int = 60) -> dict:
    snapshot, features = build_otcharts_snapshot(api_key, symbol, timeframe)
    return _evaluate(snapshot, features)


def analyze_otcfeed_mode(api_key: str, symbol: str, entry_mode: str = "standard") -> dict:
    snapshot, features = build_otcfeed_snapshot(api_key, symbol, "1m")
    return _evaluate(snapshot, features, entry_mode=entry_mode)
