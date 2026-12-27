"""Bounded, manual OTC market scanner for the V2 research workflow."""
from __future__ import annotations

from collections import Counter

from trading_commander.free_engine import analyze_otcfeed_mode

MAX_SCAN_SYMBOLS = 5


def scan_otc_symbols(api_key: str, symbols: list[str]) -> dict:
    """Analyze at most five unique Pocket Option OTC symbols, once each.

    This deliberately does not poll, retry, or place trades. Each attempted
    symbol consumes one provider candle request, so callers must show the cap.
    """
    if not api_key or not api_key.strip():
        raise ValueError("OTCFeed API key is missing.")
    unique_symbols = list(dict.fromkeys(str(item).strip() for item in symbols if str(item).strip()))
    if not unique_symbols:
        raise ValueError("Select at least one Pocket Option OTC instrument.")
    if len(unique_symbols) > MAX_SCAN_SYMBOLS:
        raise ValueError(f"Scan limited to {MAX_SCAN_SYMBOLS} unique instruments per run.")
    results = []
    for symbol in unique_symbols:
        if not symbol.startswith("po.") or not symbol.lower().endswith("_otc"):
            results.append({"symbol": symbol, "decision": "BLOCKED", "reason": "Only Pocket Option OTC symbols are accepted."})
            continue
        try:
            analysis = analyze_otcfeed_mode(api_key, symbol)
            results.append({
                "symbol": symbol,
                "decision": analysis["decision"],
                "reason": analysis["reason"],
                "price": analysis["snapshot"]["price"],
                "observed_at": analysis["snapshot"]["observed_at"],
                "feed_age_seconds": analysis["features"]["feed_age_seconds"],
                "features": analysis["features"],
            })
        except Exception as exc:
            results.append({"symbol": symbol, "decision": "NO DATA", "reason": str(exc)})
    ranked = sorted(
        results,
        key=lambda row: (row["decision"] in {"CALL", "PUT"}, -row.get("feed_age_seconds", float("inf"))),
        reverse=True,
    )
    no_trade_reasons = Counter(row["reason"] for row in results if row["decision"] == "NO TRADE")
    return {
        "results": ranked,
        "requested": len(unique_symbols),
        "signals": sum(row["decision"] in {"CALL", "PUT"} for row in results),
        "no_trade_reasons": [{"reason": reason, "count": count} for reason, count in no_trade_reasons.most_common()],
        "blocked_or_missing": sum(row["decision"] in {"BLOCKED", "NO DATA"} for row in results),
        "note": "Research only. No win rate is implied; validate every signal on Pocket Option Demo.",
    }
