"""Bounded, manual OTC market scanner for the V2 research workflow."""
from __future__ import annotations
from collections import Counter
from trading_commander.free_engine import analyze_otcfeed_mode

MAX_SCAN_SYMBOLS = 5

def _quota_error(detail: str) -> bool:
    lowered = detail.lower()
    return ("http 429" in lowered or "daily request or instrument limit reached" in lowered or "quota exceeded" in lowered or "quota exhausted" in lowered or "charts a day" in lowered or "today you opened" in lowered)

def scan_otc_symbols(api_key: str, symbols: list[str], entry_mode: str = "standard", secondary_api_key: str = "", payout_by_symbol: dict | None = None) -> dict:
    """Scan at most five OTC symbols; secondary key is attempted once after primary HTTP 429."""
    if not api_key or not api_key.strip():
        raise ValueError("OTCFeed API key is missing.")
    unique_symbols = list(dict.fromkeys(str(x).strip() for x in symbols if str(x).strip()))
    if not unique_symbols:
        raise ValueError("Select at least one Pocket Option OTC instrument.")
    if len(unique_symbols) > MAX_SCAN_SYMBOLS:
        raise ValueError(f"Scan limited to {MAX_SCAN_SYMBOLS} unique instruments per run.")
    results, requests_used = [], 0
    for symbol in unique_symbols:
        if not symbol.startswith("po.") or not symbol.lower().endswith("_otc"):
            results.append({"symbol": symbol, "decision": "BLOCKED", "reason": "Only Pocket Option OTC symbols are accepted."})
            continue
        try:
            analysis = analyze_otcfeed_mode(api_key, symbol, entry_mode=entry_mode, secondary_api_key=secondary_api_key)
            requests_used += analysis.get("provider_requests", 1)
            results.append({
                "symbol": symbol, "decision": analysis["decision"], "reason": analysis["reason"],
                "price": analysis["snapshot"]["price"], "observed_at": analysis["snapshot"]["observed_at"],
                "feed_age_seconds": analysis["features"]["feed_age_seconds"], "features": analysis["features"],
                "payout_rate": ((payout_by_symbol or {}).get(symbol) if (payout_by_symbol or {}).get(symbol) is not None else analysis["features"].get("payout")),
                "data_source_key": analysis.get("data_source_key", "primary"),
                "provider_requests": analysis.get("provider_requests", 1),
            })
        except Exception as exc:
            detail = str(exc)
            requests_used += 2 if "secondary key attempt failed" in detail.lower() else 1
            low = detail.lower()
            if _quota_error(detail): status = "QUOTA EXCEEDED"
            elif "403" in low or "plan does not include" in low or "plan_required" in low: status = "PLAN RESTRICTION"
            elif "401" in low or "api key" in low: status = "AUTH ERROR"
            else: status = "NO DATA"
            results.append({"symbol": symbol, "decision": status, "reason": detail})
    ranked = sorted(results, key=lambda row: (row["decision"] not in {"CALL", "PUT"}, row.get("feed_age_seconds", float("inf"))))
    no_trade = Counter(row["reason"] for row in results if row["decision"] == "NO TRADE")
    issues = Counter(row["decision"] for row in results if row["decision"] not in {"CALL", "PUT", "NO TRADE"})
    return {
        "results": ranked, "requested": len(unique_symbols), "requests_used": requests_used,
        "signals": sum(row["decision"] in {"CALL", "PUT"} for row in results),
        "no_trade_reasons": [{"reason": reason, "count": count} for reason, count in no_trade.most_common()],
        "blocked_or_missing": sum(row["decision"] in {"BLOCKED", "NO DATA", "QUOTA EXCEEDED", "PLAN RESTRICTION", "AUTH ERROR"} for row in results),
        "issue_counts": dict(issues), "quota_blocked": issues.get("QUOTA EXCEEDED", 0) > 0,
        "note": "Secondary key is attempted once only after primary HTTP 429; other errors never trigger failover. Research only.",
    }


def next_scan_symbol(symbols: list[str], cursor: int = 0) -> tuple[str, int]:
    """Return one unique symbol and the next round-robin cursor."""
    unique = list(dict.fromkeys(str(item).strip() for item in symbols if str(item).strip()))
    if not unique:
        raise ValueError("At least one OTC symbol is required for automatic scanning.")
    index = int(cursor) % len(unique)
    return unique[index], (index + 1) % len(unique)
