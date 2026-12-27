"""Session-level signal journal with explicit, manually confirmed outcomes."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4


VALID_OUTCOMES = {"PENDING", "WIN", "LOSS", "TIE", "UNVERIFIED"}


def new_signal(symbol: str, decision: str, price, reason: str, observed_at: str | None = None) -> dict:
    if decision not in {"CALL", "PUT"}:
        raise ValueError("Only CALL or PUT decisions can be journaled as signals.")
    return {
        "id": str(uuid4()),
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "observed_at": observed_at or "",
        "symbol": symbol,
        "decision": decision,
        "price": price,
        "reason": reason,
        "outcome": "PENDING",
        "outcome_recorded_at": "",
    }


def set_outcome(signal: dict, outcome: str) -> dict:
    normalized = str(outcome).upper()
    if normalized not in VALID_OUTCOMES:
        raise ValueError(f"Outcome must be one of: {', '.join(sorted(VALID_OUTCOMES))}.")
    updated = dict(signal)
    updated["outcome"] = normalized
    updated["outcome_recorded_at"] = datetime.now(timezone.utc).isoformat()
    return updated


def summarize(signals: list[dict]) -> dict:
    wins = sum(item.get("outcome") == "WIN" for item in signals)
    losses = sum(item.get("outcome") == "LOSS" for item in signals)
    ties = sum(item.get("outcome") == "TIE" for item in signals)
    pending = sum(item.get("outcome") == "PENDING" for item in signals)
    unverified = sum(item.get("outcome") == "UNVERIFIED" for item in signals)
    decided = wins + losses
    return {
        "total": len(signals),
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "pending": pending,
        "unverified": unverified,
        "decided": decided,
        "win_rate": (wins / decided * 100.0) if decided else None,
    }
