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


def _weighted_standard_signal(features: dict) -> tuple[str, dict, str]:
    """Flexible majority scoring: indicators contribute evidence instead of acting as hard gates."""
    rsi = features["rsi_14"]
    range_pct = features["range_14_pct"]

    momentum_5m = features["change_5m_pct"]
    movement_1m = features["change_1m_pct"]
    # A material 5-minute momentum conflict with the moving-average trend is
    # a directional contradiction, not something RSI or the last candle may
    # outweigh. Tiny counter-moves remain eligible for partial credit below.
    strong_direction_conflict = (
        (features["sma_5"] > features["sma_20"] and momentum_5m < -0.03)
        or (features["sma_5"] < features["sma_20"] and momentum_5m > 0.03)
    )
    # Small counter-moves are treated as weak opposing evidence, not an automatic
    # veto. Larger counter-moves still receive no support and can keep the model out.
    call_parts = {
        "trend": 2.0 if features["sma_5"] > features["sma_20"] else 0.0,
        "momentum_5m": 2.0 if momentum_5m > 0 else 0.5 if -0.03 <= momentum_5m < 0 else 0.0,
        "rsi": 1.0 if 52 <= rsi <= 72 else 0.5 if 48 <= rsi < 52 or 72 < rsi <= 78 else 0.0,
        "movement_1m": 1.0 if movement_1m > 0 else 0.25 if -0.02 <= movement_1m < 0 else 0.0,
    }
    put_parts = {
        "trend": 2.0 if features["sma_5"] < features["sma_20"] else 0.0,
        "momentum_5m": 2.0 if momentum_5m < 0 else 0.5 if 0 < momentum_5m <= 0.03 else 0.0,
        "rsi": 1.0 if 28 <= rsi <= 48 else 0.5 if 22 <= rsi < 28 or 48 < rsi <= 52 else 0.0,
        "movement_1m": 1.0 if movement_1m < 0 else 0.25 if 0 < movement_1m <= 0.02 else 0.0,
    }

    # Volatility reduces confidence gradually; it no longer blocks every otherwise
    # directional setup at a single fixed threshold.
    volatility_penalty = min(1.5, max(0.0, range_pct - 0.8) * 0.5)
    call_score = max(0.0, sum(call_parts.values()) - volatility_penalty)
    put_score = max(0.0, sum(put_parts.values()) - volatility_penalty)
    call_votes = sum(call_parts[key] > 0 for key in ("trend", "momentum_5m", "movement_1m"))
    put_votes = sum(put_parts[key] > 0 for key in ("trend", "momentum_5m", "movement_1m"))
    margin = abs(call_score - put_score)

    # One clear directional input plus a supporting weighted score is enough.
    # A flat market or a near tie remains NO TRADE.
    if strong_direction_conflict:
        decision = "NO TRADE"
        chosen_score = max(call_score, put_score)
    elif call_score >= 2.5 and call_score - put_score >= 0.75 and call_votes >= 1:
        decision = "CALL"
        chosen_score = call_score
    elif put_score >= 2.5 and put_score - call_score >= 0.75 and put_votes >= 1:
        decision = "PUT"
        chosen_score = put_score
    else:
        decision = "NO TRADE"
        chosen_score = max(call_score, put_score)

    diagnostics = {
        "rules_version": "weighted-majority-v2",
        "scoring_method": "weighted evidence with partial credit for small counter-moves; not probability",
        "signal_policy": "balanced-small-counter-move-v1",
        "small_counter_move_tolerance": {"momentum_5m_pct": 0.03, "movement_1m_pct": 0.02},
        "call_score": round(call_score, 3),
        "put_score": round(put_score, 3),
        "score_scale_max": 6.0,
        "score_margin": round(margin, 3),
        "call_votes": call_votes,
        "put_votes": put_votes,
        "volatility_penalty": round(volatility_penalty, 3),
        "volatility_blocked": False,
        "strong_direction_conflict": strong_direction_conflict,
        "call_components": call_parts,
        "put_components": put_parts,
        "failed_conditions": [] if decision != "NO TRADE" else [
            "Strong trend/momentum conflict, directional score below 2.5, score margin below 0.75, or no directional evidence."
        ],
    }
    reason = (
        f"Weighted majority selected {decision}: CALL {call_score:.2f}/6 vs "
        f"PUT {put_score:.2f}/6; volatility penalty {volatility_penalty:.2f}. "
        "Scores are evidence weights, not win probabilities."
        if decision != "NO TRADE"
        else (
            f"Weighted majority: no clear edge yet (CALL {call_score:.2f}/6, "
            f"PUT {put_score:.2f}/6, margin {margin:.2f})."
        )
    )
    diagnostics["signal_strength_score"] = round(chosen_score / 6.0 * 100.0, 1)
    return decision, diagnostics, reason


def _evaluate(snapshot, features: dict, entry_mode: str = "standard") -> dict:
    """Evaluate signals using flexible weighted voting for AUTO's Standard profile."""
    if entry_mode not in {"standard", "relaxed_test"}:
        raise ValueError("Unknown entry mode.")

    _validate_signal_features(features)

    if entry_mode == "standard":
        decision, diagnostics, reason = _weighted_standard_signal(features)
        profile_label = "Weighted Standard v2 • Balanced"
    else:
        # Keep the experimental profile isolated from AUTO; it is not a production entry path.
        profile_label = "Relaxed Entry TEST"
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
        volatility = features["range_14_pct"]
        if volatility > max_range_pct:
            decision = "NO TRADE"
            reason = (
                f"{profile_label}: volatility filter blocked the setup "
                f"(14-bar range {volatility:.3f}% exceeds {max_range_pct:.2f}%)."
            )
        elif bullish:
            decision = "CALL"
            reason = f"{profile_label}: bullish setup."
        elif bearish:
            decision = "PUT"
            reason = f"{profile_label}: bearish setup."
        else:
            decision = "NO TRADE"
            reason = f"{profile_label}: directional conditions are not aligned."
        diagnostics = _build_diagnostics(features, entry_mode, bullish, bearish, max_range_pct)

    return {
        "snapshot": snapshot.model_dump(mode="json"),
        "features": features,
        "decision": decision,
        "reason": reason,
        "diagnostics": diagnostics,
        "entry_mode": entry_mode,
        "signal_profile": profile_label,
        "engine": "Deterministic weighted technical rules (not ChatGPT/Claude)",
    }

def analyze_free_mode(symbol: str) -> dict:
    snapshot, features = build_free_snapshot(symbol)
    return _evaluate(snapshot, features)


def analyze_otcharts_mode(api_key: str, symbol: str, timeframe: int = 60) -> dict:
    snapshot, features = build_otcharts_snapshot(api_key, symbol, timeframe)
    return _evaluate(snapshot, features)


def _quota_exhausted(error: Exception) -> bool:
    """Only a documented daily-quota code may trigger secondary-key failover."""
    return "daily_quota_exceeded" in str(error).lower()


def analyze_otcfeed_mode(
    api_key: str,
    symbol: str,
    entry_mode: str = "standard",
    secondary_api_key: str = "",
    primary_quota_exhausted: bool = False,
) -> dict:
    """Use the secondary key directly after a confirmed primary quota exhaustion."""
    if primary_quota_exhausted:
        if not secondary_api_key:
            raise FreeFeedError("Primary OTCFeed quota is exhausted and no secondary key is configured.")
        try:
            snapshot, features = build_otcfeed_snapshot(secondary_api_key, symbol, "1m")
        except FreeFeedError as secondary_error:
            raise FreeFeedError(f"Secondary key attempt failed: {secondary_error}") from secondary_error
        result = _evaluate(snapshot, features, entry_mode=entry_mode)
        result.update({
            "data_source_key": "secondary",
            "provider_requests": 1,
            "failover_reason": "Primary OTCFeed quota was already confirmed exhausted; secondary key used directly.",
        })
        return result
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
            "failover_reason": "Primary OTCFeed returned the documented daily_quota_exceeded code.",
        })
        return result
