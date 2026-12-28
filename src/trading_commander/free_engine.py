from trading_commander.free_market_data import build_free_snapshot
from trading_commander.otcharts_feed import build_otcharts_snapshot
from trading_commander.otcfeed import build_otcfeed_snapshot
from trading_commander.free_market_data import FreeFeedError


def _evaluate(snapshot, features: dict, entry_mode: str = "standard") -> dict:
    """Return a directional signal only when profile-specific quality filters pass."""
    if entry_mode not in {"standard", "relaxed_test"}:
        raise ValueError("Unknown entry mode.")

    if entry_mode == "relaxed_test":
        profile_label = "Relaxed Entry TEST"
        # TEST profile: wider momentum/RSI tolerance and volatility ceiling.
        # Direction still requires SMA alignment and positive/negative 5m momentum.
        max_range_pct = 1.5
        bullish = (
            features["sma_5"] > features["sma_20"]
            and features["change_5m_pct"] > 0
            and 45 <= features["rsi_14"] <= 75
            and features["change_1m_pct"] >= -0.05
        )
        bearish = (
            features["sma_5"] < features["sma_20"]
            and features["change_5m_pct"] < 0
            and 25 <= features["rsi_14"] <= 55
            and features["change_1m_pct"] <= 0.05
        )
    else:
        profile_label = "Standard"
        max_range_pct = 0.8
        bullish = (
            features["sma_5"] > features["sma_20"]
            and features["change_5m_pct"] > 0
            and 52 <= features["rsi_14"] <= 68
            and features["change_1m_pct"] > 0
        )
        bearish = (
            features["sma_5"] < features["sma_20"]
            and features["change_5m_pct"] < 0
            and 32 <= features["rsi_14"] <= 48
            and features["change_1m_pct"] < 0
        )

    volatility = features["range_14_pct"]
    if volatility > max_range_pct:
        decision = "NO TRADE"
        reason = (
            f"{profile_label}: volatility filter blocked the setup "
            f"(14-bar range {volatility:.3f}% exceeds {max_range_pct:.2f}%)."
        )
    elif bullish:
        decision = "CALL"
        reason = f"{profile_label}: bullish alignment confirmed across SMA, 5m momentum, RSI and 1m movement."
    elif bearish:
        decision = "PUT"
        reason = f"{profile_label}: bearish alignment confirmed across SMA, 5m momentum, RSI and 1m movement."
    else:
        decision = "NO TRADE"
        reason = (
            f"{profile_label}: entry conditions are not aligned. "
            "SMA, momentum, RSI and short-term movement must agree; no direction was forced."
        )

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


def _quota_exhausted(error: Exception) -> bool:
    """Recognize explicit provider quota responses without retrying generic 403 errors."""
    message = str(error).lower()
    return any(marker in message for marker in (
        "http 429",
        "daily request or instrument limit reached",
        "quota exceeded",
        "charts a day",
        "today you opened",
        "daily chart limit",
    ))


def analyze_otcfeed_mode(api_key: str, symbol: str, entry_mode: str = "standard", secondary_api_key: str = "") -> dict:
    """Fail over once only when the primary key returns an explicit quota/rate-limit response."""
    try:
        snapshot, features = build_otcfeed_snapshot(api_key, symbol, "1m")
        result = _evaluate(snapshot, features, entry_mode=entry_mode)
        result.update({"data_source_key": "primary", "provider_requests": 1})
        return result
    except FreeFeedError as primary_error:
        if not secondary_api_key or not _quota_exhausted(primary_error):
            raise
        try:
            snapshot, features = build_otcfeed_snapshot(secondary_api_key, symbol, "1m")
        except FreeFeedError as secondary_error:
            raise FreeFeedError(
                f"Primary key quota exhausted; secondary key attempt failed: {secondary_error}"
            ) from secondary_error
        result = _evaluate(snapshot, features, entry_mode=entry_mode)
        result.update({
            "data_source_key": "secondary",
            "provider_requests": 2,
            "failover_reason": "Primary OTCFeed key reached its request/rate limit.",
        })
        return result
