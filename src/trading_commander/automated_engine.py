from __future__ import annotations

from datetime import datetime, timezone

from trading_commander.ai_providers import assess_with_claude, assess_with_openai
from trading_commander.consensus import evaluate_consensus
from trading_commander.market_data import latest_completed_snapshot


def run_automated_analysis(
    *, symbol: str, asset_class: str, twelve_data_key: str,
    openai_key: str, openai_model: str, anthropic_key: str, anthropic_model: str,
):
    snapshot, bars, features = latest_completed_snapshot(symbol, asset_class, twelve_data_key)
    now = datetime.now(timezone.utc)
    if features["feed_age_seconds"] > 180:
        raise ValueError(
            f"Latest completed candle is {features['feed_age_seconds']:.0f}s old; "
            "the engine refuses to create a signal from stale data."
        )
    payload = snapshot.model_dump(mode="json")
    # Both models receive the exact same immutable snapshot and feature payload.
    chatgpt = assess_with_openai(payload, features, openai_key, openai_model)
    claude = assess_with_claude(payload, features, anthropic_key, anthropic_model)
    result = evaluate_consensus(
        snapshot, chatgpt, claude, now=now, max_age_seconds=180
    )
    return {
        "snapshot": payload,
        "features": features,
        "chatgpt": chatgpt.model_dump(mode="json"),
        "claude": claude.model_dump(mode="json"),
        "consensus": result.model_dump(mode="json"),
        "bars_count": len(bars),
    }
