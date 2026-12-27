from trading_commander.free_market_data import build_free_snapshot
from trading_commander.otcharts_feed import build_otcharts_snapshot
from trading_commander.otcfeed import build_otcfeed_snapshot


def _evaluate(snapshot, features: dict, entry_mode: str = "standard") -> dict:
    if entry_mode not in {"standard", "relaxed_test"}:
        raise ValueError("Unknown entry mode.")

    if entry_mode == "relaxed_test":
        # Experimental CALL/PUT-only profile. For valid market data, always
        # classify direction; this is a forced directional bias, not a trade
        # quality filter or a recommendation. Feed/data errors still block analysis.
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
        if not bullish and not bearish:
            # Majority vote across independent directional indicators.
            votes = (
                (1 if features["sma_5"] > features["sma_20"] else -1 if features["sma_5"] < features["sma_20"] else 0)
                + (1 if features["change_5m_pct"] > 0 else -1 if features["change_5m_pct"] < 0 else 0)
                + (1 if features["change_1m_pct"] > 0 else -1 if features["change_1m_pct"] < 0 else 0)
                + (1 if features["rsi_14"] >= 50 else -1)
            )
            # Deterministic tie-break: 5m momentum, then SMA alignment,
            # then RSI midpoint. A tie still produces a directional label.
            if votes == 0:
                if features["change_5m_pct"] != 0:
                    votes = 1 if features["change_5m_pct"] > 0 else -1
                elif features["sma_5"] != features["sma_20"]:
                    votes = 1 if features["sma_5"] > features["sma_20"] else -1
                else:
                    votes = 1 if features["rsi_14"] >= 50 else -1
            bullish = votes >= 0
            bearish = not bullish
    else:
        bullish = features["sma_5"] > features["sma_20"] and features["change_5m_pct"] > 0 and 52 <= features["rsi_14"] <= 68 and features["change_1m_pct"] > 0
        bearish = features["sma_5"] < features["sma_20"] and features["change_5m_pct"] < 0 and 32 <= features["rsi_14"] <= 48 and features["change_1m_pct"] < 0
        max_range_pct = 0.8
        profile_label = "Standard"
        if not bullish and not bearish:
            # Standard keeps its original preferred alignment rules, but when
            # they do not align it still emits the dominant direction.
            votes = (
                (1 if features["sma_5"] > features["sma_20"] else -1 if features["sma_5"] < features["sma_20"] else 0)
                + (1 if features["change_5m_pct"] > 0 else -1 if features["change_5m_pct"] < 0 else 0)
                + (1 if features["change_1m_pct"] > 0 else -1 if features["change_1m_pct"] < 0 else 0)
                + (1 if features["rsi_14"] >= 50 else -1)
            )
            if votes == 0:
                if features["change_5m_pct"] != 0:
                    votes = 1 if features["change_5m_pct"] > 0 else -1
                elif features["sma_5"] != features["sma_20"]:
                    votes = 1 if features["sma_5"] > features["sma_20"] else -1
                else:
                    votes = 1 if features["rsi_14"] >= 50 else -1
            bullish = votes >= 0
            bearish = not bullish
    if entry_mode == "relaxed_test":
        if bullish:
            decision, reason = "CALL", f"{profile_label}: CALL/PUT-only experimental directional classification. " + (
                "Standard bullish conditions aligned." if features["range_14_pct"] <= max_range_pct
                else "CALL selected by directional vote despite elevated volatility; signal quality is not confirmed."
            )
        else:
            decision, reason = "PUT", f"{profile_label}: CALL/PUT-only experimental directional classification. " + (
                "Standard bearish conditions aligned." if features["range_14_pct"] <= max_range_pct
                else "PUT selected by directional vote despite elevated volatility; signal quality is not confirmed."
            )
    elif bullish:
        decision, reason = "CALL", f"{profile_label}: CALL selected from bullish alignment or the dominant directional vote. This is not a quality-filtered entry."
    elif bearish:
        decision, reason = "PUT", f"{profile_label}: PUT selected from bearish alignment or the dominant directional vote. This is not a quality-filtered entry."
    else:
        decision, reason = "NO TRADE", f"{profile_label}: directional vote selected a side despite mixed indicators."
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
