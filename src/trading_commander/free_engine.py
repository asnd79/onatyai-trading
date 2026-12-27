from trading_commander.free_market_data import build_free_snapshot

def analyze_free_mode(symbol: str) -> dict:
    snapshot, f = build_free_snapshot(symbol)
    bullish = f["sma_5"] > f["sma_20"] and f["change_5m_pct"] > 0 and 52 <= f["rsi_14"] <= 68 and f["change_1m_pct"] > 0
    bearish = f["sma_5"] < f["sma_20"] and f["change_5m_pct"] < 0 and 32 <= f["rsi_14"] <= 48 and f["change_1m_pct"] < 0
    if f["range_14_pct"] > 0.8:
        decision, reason = "NO TRADE", "Short-term range is unusually wide; volatility filter blocked the signal."
    elif bullish:
        decision, reason = "CALL", "SMA5>SMA20, positive 5-minute momentum, RSI bullish band, and latest candle positive."
    elif bearish:
        decision, reason = "PUT", "SMA5<SMA20, negative 5-minute momentum, RSI bearish band, and latest candle negative."
    else:
        decision, reason = "NO TRADE", "The free technical rules do not show a sufficiently aligned setup."
    return {"snapshot":snapshot.model_dump(mode="json"),"features":f,"decision":decision,"reason":reason,"engine":"Free deterministic technical rules (not ChatGPT/Claude)"}
