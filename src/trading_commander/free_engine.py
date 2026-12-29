from math import isfinite

from trading_commander.free_market_data import build_free_snapshot
from trading_commander.otcharts_feed import build_otcharts_snapshot
from trading_commander.otcfeed import build_otcfeed_snapshot
from trading_commander.free_market_data import FreeFeedError

# Automated paper trading must never inherit an experimental/relaxed entry profile.
AUTO_ENTRY_MODE = "standard"


def _validate_signal_features(features: dict) -> None:
    """Fail closed before indicator comparisons if any signal input is malformed."""
    if not isinstance(features, dict):
        raise FreeFeedError("Signal feature validation failed: feature payload is not an object.")

    required = ("sma_5", "sma_20", "change_5m_pct", "rsi_14", "change_1m_pct", "range_14_pct")
    for field in required:
        if field not in features:
            raise FreeFeedError(f"Signal feature validation failed: missing {field}.")
        value = features[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
            raise FreeFeedError(f"Signal feature validation failed: {field} must be a finite number.")

    if features["sma_5"] <= 0 or features["sma_20"] <= 0:
        raise FreeFeedError("Signal feature validation failed: moving averages must be positive.")
    if not 0 <= features["rsi_14"] <= 100:
        raise FreeFeedError("Signal feature validation failed: RSI must be between 0 and 100.")
    if features["range_14_pct"] < 0:
        raise FreeFeedError("Signal feature validation failed: volatility range cannot be negative.")


def _build_diagnostics(features: dict, entry_mode: str, bullish: bool, bearish: bool, max_range_pct: float) -> dict:
    """Explain each existing entry rule without changing the signal decision."""
    if entry_mode == "relaxed_test":
        call_rsi_band = (45, 75)
        put_rsi_band = (25, 55)
        call_last_candle = features["change_1m_pct"] >= -0.05
        put_last_candle = features["change_1m_pct"] <= 0.05
        call_last_label = "Latest 1-minute change is below the -0.05% tolerance"
        put_last_label = "Latest 1-minute change is above the +0.05% tolerance"
    else:
        call_rsi_band = (52, 68)
        put_rsi_band = (32, 48)
        call_last_candle = features["change_1m_pct"] > 0
        put_last_candle = features["change_1m_pct"] < 0
        call_last_label = "Latest 1-minute change is not positive"
        put_last_label = "Latest 1-minute change is not negative"

    checks = {
        "trend_bullish": features["sma_5"] > features["sma_20"],
        "momentum_5m_bullish": features["change_5m_pct"] > 0,
        "rsi_bullish_band": call_rsi_band[0] <= features["rsi_14"] <= call_rsi_band[1],
        "last_candle_bullish": call_last_candle,
        "trend_bearish": features["sma_5"] < features["sma_20"],
        "momentum_5m_bearish": features["change_5m_pct"] < 0,
        "rsi_bearish_band": put_rsi_band[0] <= features["rsi_14"] <= put_rsi_band[1],
        "last_candle_bearish": put_last_candle,
        "volatility_within_limit": features["range_14_pct"] <= max_range_pct,
    }
    call_keys = ("trend_bullish", "momentum_5m_bullish", "rsi_bullish_band", "last_candle_bullish")
    put_keys = ("trend_bearish", "momentum_5m_bearish", "rsi_bearish_band", "last_candle_bearish")
    labels = {
        "trend_bullish": "SMA5 is not above SMA20",
        "momentum_5m_bullish": "5-minute momentum is not positive",
        "rsi_bullish_band": f"RSI is outside the CALL band ({call_rsi_band[0]}–{call_rsi_band[1]})",
        "last_candle_bullish": call_last_label,
        "trend_bearish": "SMA5 is not below SMA20",
        "momentum_5m_bearish": "5-minute momentum is not negative",
        "rsi_bearish_band": f"RSI is outside the PUT band ({put_rsi_band[0]}–{put_rsi_band[1]})",
        "last_candle_bearish": put_last_label,
    }
    call_failed = [labels[key] for key in call_keys if not checks[key]]
    put_failed = [labels[key] for key in put_keys if not checks[key]]
    volatility_blocked = not checks["volatility_within_limit"]

    failed_conditions = []
    if volatility_blocked:
        failed_conditions.append(
            f"14-bar range {features['range_14_pct']:.3f}% exceeds the {max_range_pct:.2f}% limit"
        )
    elif not bullish and not bearish:
        failed_conditions.extend(f"CALL: {item}" for item in call_failed)
        failed_conditions.extend(f"PUT: {item}" for item in put_failed)

    return {
        "checks": checks,
        "failed_conditions": failed_conditions,
        "call_failed_conditions": call_failed,
        "put_failed_conditions": put_failed,
        "call_conditions_met": bullish,
        "put_conditions_met": bearish,
        "volatility_blocked": volatility_blocked,
        "range_limit_pct": max_range_pct,
        "rules_version": "diagnostics-v1-same-entry-rules",
    }


def _evaluate(snapshot, features: dict, entry_mode: str = "standard") -> dict:
    """Return a directional signal only when profile-specific quality filters pass."""
    if entry_mode not in {"standard", "relaxed_test"}:
        raise ValueError("Unknown entry mode.")

    _validate_signal_features(features)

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

    diagnostics = _build_diagnostics(features, entry_mode, bullish, bearish, max_range_pct)

    return {
        "snapshot": snapshot.model_dump(mode="json"),
        "features": features,
        "decision": decision,
        "reason": reason,
        "diagnostics": diagnostics,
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
