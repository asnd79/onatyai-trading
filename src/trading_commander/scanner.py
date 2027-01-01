"""Bounded, manual OTC market scanner for the V2 research workflow."""
from __future__ import annotations
from collections import Counter
import re
from datetime import datetime, timezone
from trading_commander.data_quality import build_data_quality
from trading_commander.free_engine import analyze_otcfeed_mode

MAX_SCAN_SYMBOLS = 5


def _quota_error(detail: str) -> bool:
    lowered = detail.lower()
    return ("daily_quota_exceeded" in lowered or "daily request quota exhausted" in lowered or "daily request or instrument limit reached" in lowered or "quota exceeded" in lowered or "quota exhausted" in lowered or "charts a day" in lowered or "today you opened" in lowered)


def _classify_provider_error(detail: str) -> tuple[str, str, bool]:
    """Return a stable category/code and whether a later cycle may retry."""
    lowered = str(detail).lower()
    if "candle continuity failure" in lowered:
        return "DATA RECOVERY", "CANDLE_CONTINUITY_RECOVERY", True
    if "rate_limited" in lowered or "per-minute rate limit" in lowered:
        return "RATE LIMITED", "RATE_LIMITED", True
    if "http 429" in lowered:
        return "RATE LIMIT UNKNOWN", "UNCLASSIFIED_HTTP_429", False
    if _quota_error(detail):
        return "QUOTA EXCEEDED", "QUOTA_EXHAUSTED", False
    if "http 401" in lowered or "api key" in lowered or "authentication" in lowered:
        return "AUTH ERROR", "AUTHENTICATION_FAILED", False
    if ("http 403" in lowered or "plan does not include" in lowered or "not included in your plan" in lowered or "unavailable on this plan" in lowered or "plan_required" in lowered):
        return "PLAN RESTRICTION", "PLAN_RESTRICTED", False
    if "candle continuity failure" in lowered:
        return "DATA RECOVERY", "CANDLE_CONTINUITY_RECOVERY", True
    if any(token in lowered for token in ("timeout", "connection", "urlopen error", "http 5")):
        return "PROVIDER UNAVAILABLE", "PROVIDER_UNAVAILABLE", True
    if any(token in lowered for token in (
        "malformed candle", "invalid candle", "missing minutes", "stale",
        "fewer than 30 completed", "invalid response", "invalid candle list", "signal feature validation failed",
    )):
        return "INVALID DATA", "INVALID_MARKET_DATA", False
    return "NO DATA", "UNKNOWN_PROVIDER_ERROR", False


def _payout_provenance(symbol: str, analysis: dict, payout_by_symbol: dict | None) -> dict:
    catalogue_quote = (payout_by_symbol or {}).get(symbol)
    catalogue_value = catalogue_quote.get("value") if isinstance(catalogue_quote, dict) and "value" in catalogue_quote else catalogue_quote
    analysis_quote = analysis.get("features", {}).get("payout")
    value = analysis_quote if analysis_quote is not None else catalogue_value
    source = "OTCFeed candle response" if analysis_quote is not None else "OTCFeed public catalogue" if catalogue_value is not None else "unavailable"
    observed_at = catalogue_quote.get("observed_at") if analysis_quote is None and isinstance(catalogue_quote, dict) else None
    return {
        "payout_rate": value,
        "payout_source": source,
        "payout_observed_at": observed_at,
    }


def scan_otc_symbols(
    api_key: str,
    symbols: list[str],
    entry_mode: str = "standard",
    secondary_api_key: str = "",
    payout_by_symbol: dict | None = None,
    primary_quota_exhausted: bool = False,
) -> dict:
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
            analysis = analyze_otcfeed_mode(
                api_key, symbol, entry_mode=entry_mode, secondary_api_key=secondary_api_key,
                primary_quota_exhausted=primary_quota_exhausted,
            )
            requests_used += analysis.get("provider_requests", 1)
            features = analysis.get("features", {})
            payout = _payout_provenance(symbol, analysis, payout_by_symbol)
            results.append({
                "symbol": symbol, "decision": analysis["decision"], "reason": analysis["reason"],
                "price": analysis["snapshot"]["price"], "observed_at": analysis["snapshot"]["observed_at"],
                "feed_age_seconds": features["feed_age_seconds"], "features": features, "diagnostics": analysis.get("diagnostics", {}),
                **payout,
                "data_quality": build_data_quality(features),
                "data_source_key": analysis.get("data_source_key", "primary"),
                "provider_requests": analysis.get("provider_requests", 1),
            })
        except Exception as exc:
            detail = str(exc)
            requests_used += 1 if primary_quota_exhausted else (2 if "secondary key attempt failed" in detail.lower() else 1)
            status, error_code, retryable = _classify_provider_error(detail)
            progress_match = re.search(r"latest continuous segment has\s+(\d+)\s+completed candles \(minimum\s+(\d+)\)", detail, re.IGNORECASE)
            continuity_progress = ({
                "available": int(progress_match.group(1)),
                "required": int(progress_match.group(2)),
                "remaining": max(0, int(progress_match.group(2)) - int(progress_match.group(1))),
            } if progress_match else None)
            results.append({
                "symbol": symbol, "decision": status, "reason": detail,
                "continuity_progress": continuity_progress,
                "error_code": error_code, "error_category": status,
                "retryable_on_later_cycle": retryable,
                "data_quality": {"status": "UNAVAILABLE", "is_predictive_score": False},
            })
    ranked = sorted(results, key=lambda row: (row["decision"] not in {"CALL", "PUT"}, row.get("feed_age_seconds", float("inf"))))
    no_trade = Counter(row["reason"] for row in results if row["decision"] == "NO TRADE")
    issues = Counter(row["decision"] for row in results if row["decision"] not in {"CALL", "PUT", "NO TRADE"})
    return {
        "results": ranked, "requested": len(unique_symbols), "requests_used": requests_used,
        "signals": sum(row["decision"] in {"CALL", "PUT"} for row in results),
        "no_trade_reasons": [{"reason": reason, "count": count} for reason, count in no_trade.most_common()],
        "blocked_or_missing": sum(1 for row in results if row["decision"] not in {"CALL", "PUT", "NO TRADE"}),
        "issue_counts": dict(issues), "quota_blocked": issues.get("QUOTA EXCEEDED", 0) > 0,
        "note": "Secondary key is attempted only after an explicit daily_quota_exceeded response; per-minute rate limits are classified separately and unclassified HTTP 429 responses never trigger failover. Research only.",
    }


def next_scan_symbol(symbols: list[str], cursor: int = 0) -> tuple[str, int]:
    """Return one unique symbol and the next round-robin cursor."""
    unique = list(dict.fromkeys(str(item).strip() for item in symbols if str(item).strip()))
    if not unique:
        raise ValueError("At least one OTC symbol is required for automatic scanning.")
    index = int(cursor) % len(unique)
    return unique[index], (index + 1) % len(unique)
