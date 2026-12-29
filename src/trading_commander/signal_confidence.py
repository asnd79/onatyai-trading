"""Transparent, non-probabilistic signal quality index with conservative history context."""
from __future__ import annotations

from math import isfinite
from trading_commander.performance import wilson_interval
from trading_commander.signal_context import analyze_signal_context

MIN_HISTORY = 20


def signal_confidence_index(row: dict, trades: list[dict] | None = None) -> dict:
    """Return an informational quality index; never changes or blocks the entry decision."""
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

    context = analyze_signal_context(row.get("features") or {}, decision)
    technical = max(0.0, min(100.0, raw))
    separation = max(0.0, min(1.0, margin / 3.0))
    volatility_quality = max(0.0, min(1.0, 1.0 - penalty / 1.5))
    agreement = context.get("directional_agreement_pct", 50.0) if context.get("available") else 50.0
    base = 0.65 * technical + 15.0 * separation + 10.0 * volatility_quality + 0.10 * agreement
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
    context_fields = {"context": context}
    if len(history) >= MIN_HISTORY:
        interval = wilson_interval(wins, losses)
        lower = interval[0] if interval else None
        index = round(0.7 * base + 0.3 * lower, 1)
        return {
            "index": index, "label": "history_supported",
            "basis": "65% technical score + 15% score separation + 10% volatility + 10% timeframe agreement; 30% historical Wilson lower bound after 20 same-pair/direction decisions.",
            "historical_closed": len(history), "historical_wins": wins,
            "historical_losses": losses, "historical_win_rate": round(wins / len(history) * 100, 1),
            "historical_wilson_lower": round(lower, 1), "is_probability": False,
            **context_fields,
        }
    return {
        "index": round(base, 1), "label": "technical_only",
        "basis": "Current technical/context index only; insufficient same-pair/direction history.",
        "historical_closed": len(history), "historical_required": MIN_HISTORY,
        "is_probability": False, **context_fields,
    }
