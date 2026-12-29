"""Transparent, non-probabilistic signal quality index with conservative history context."""
from __future__ import annotations

from math import isfinite
from trading_commander.performance import wilson_interval

MIN_HISTORY = 20


def signal_confidence_index(row: dict, trades: list[dict] | None = None) -> dict:
    """Return a quality index (not a probability); never changes or blocks the entry decision."""
    diagnostics = row.get("diagnostics") or {}
    decision = row.get("decision")
    if decision not in {"CALL", "PUT"}:
        return {"index": None, "label": "not_applicable", "basis": "No directional signal."}
    try:
        raw = float(diagnostics.get("signal_strength_score"))
        margin = float(diagnostics.get("score_margin"))
        penalty = float(diagnostics.get("volatility_penalty", 0))
        if not all(isfinite(x) for x in (raw, margin, penalty)):
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        return {"index": None, "label": "unavailable", "basis": "Required signal diagnostics are unavailable."}

    technical = max(0.0, min(100.0, raw))
    separation = max(0.0, min(1.0, margin / 3.0))
    volatility_quality = max(0.0, min(1.0, 1.0 - penalty / 1.5))
    base = 0.75 * technical + 15.0 * separation + 10.0 * volatility_quality
    quality = row.get("data_quality") or {}
    if quality.get("status") == "DEGRADED":
        base *= 0.9
    elif quality.get("status") == "UNAVAILABLE":
        base *= 0.8
    base = max(0.0, min(100.0, base))

    symbol = str(row.get("symbol") or "")
    history = [
        t for t in (trades or [])
        if isinstance(t, dict) and t.get("status") == "CLOSED"
        and t.get("outcome") in {"WIN", "LOSS"}
        and t.get("symbol") == symbol and t.get("decision") == decision
    ]
    wins = sum(t.get("outcome") == "WIN" for t in history)
    losses = len(history) - wins
    if len(history) >= MIN_HISTORY:
        interval = wilson_interval(wins, losses)
        lower = interval[0] if interval else None
        index = round(0.7 * base + 0.3 * lower, 1)
        return {
            "index": index, "label": "history_supported",
            "basis": "70% current technical quality + 30% same-pair/direction Wilson lower bound.",
            "historical_closed": len(history), "historical_wins": wins,
            "historical_losses": losses, "historical_win_rate": round(wins / len(history) * 100, 1),
            "historical_wilson_lower": round(lower, 1), "is_probability": False,
        }
    return {
        "index": round(base, 1), "label": "technical_only",
        "basis": "Current technical quality only; insufficient same-pair/direction history.",
        "historical_closed": len(history), "historical_required": MIN_HISTORY,
        "is_probability": False,
    }
