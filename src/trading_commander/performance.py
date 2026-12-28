"""Evidence-based performance statistics for closed virtual OTC trades.

Win-rate confidence intervals use the Wilson score interval. Open trades, ties,
pending records, and unverified outcomes are excluded from the win-rate denominator.
All monetary metrics use recorded settlement P/L, not assumed future returns.
"""
from __future__ import annotations

from collections import defaultdict
from math import sqrt


def wilson_interval(wins: int, losses: int, z: float = 1.959963984540054) -> tuple[float, float] | None:
    """Return a two-sided Wilson score interval in percent, or None without W/L."""
    n = int(wins) + int(losses)
    if n <= 0:
        return None
    if wins < 0 or losses < 0:
        raise ValueError("Wins and losses cannot be negative.")
    p = wins / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    margin = z * sqrt((p * (1 - p) / n) + (z2 / (4 * n * n))) / denom
    return (max(0.0, (center - margin) * 100), min(100.0, (center + margin) * 100))


def _closed(trades: list[dict]) -> list[dict]:
    return [
        trade for trade in trades
        if trade.get("status") == "CLOSED"
        and trade.get("outcome") in {"WIN", "LOSS", "TIE"}
        and trade.get("pnl") is not None
        and trade.get("stake") is not None
    ]


def performance_summary(trades: list[dict]) -> dict:
    """Summarize settled paper trades without treating pending/open rows as outcomes."""
    closed = _closed(trades)
    wins = [t for t in closed if t["outcome"] == "WIN"]
    losses = [t for t in closed if t["outcome"] == "LOSS"]
    ties = [t for t in closed if t["outcome"] == "TIE"]
    decided = len(wins) + len(losses)
    win_rate = len(wins) / decided * 100 if decided else None
    interval = wilson_interval(len(wins), len(losses))
    pnl_values = [float(t["pnl"]) for t in closed]
    stakes = [float(t["stake"]) for t in closed]
    net_pnl = sum(pnl_values)
    total_stake = sum(stakes)
    gross_profit = sum(max(0.0, p) for p in pnl_values)
    gross_loss = sum(-min(0.0, p) for p in pnl_values)
    payout_values = [float(t["payout_rate"]) for t in closed if t.get("payout_rate") is not None]
    avg_payout = sum(payout_values) / len(payout_values) if payout_values else None
    breakeven = (1 / (1 + avg_payout) * 100) if avg_payout is not None and avg_payout > 0 else None

    if decided < 30:
        reliability = "Very small sample: descriptive only; do not infer a stable edge."
    elif interval and interval[0] <= (breakeven or 50) <= interval[1]:
        reliability = "Uncertain: 95% interval still includes the estimated break-even rate."
    elif interval and breakeven is not None and interval[0] > breakeven:
        reliability = "Promising sample only: lower 95% bound exceeds estimated break-even; continue forward testing."
    else:
        reliability = "No demonstrated edge: interval does not establish performance above break-even."

    per_symbol = defaultdict(list)
    for trade in closed:
        per_symbol[str(trade.get("symbol", "UNKNOWN"))].append(trade)

    by_symbol = {}
    for symbol, rows in sorted(per_symbol.items()):
        w = sum(row["outcome"] == "WIN" for row in rows)
        l = sum(row["outcome"] == "LOSS" for row in rows)
        n = w + l
        ci = wilson_interval(w, l)
        by_symbol[symbol] = {
            "closed": len(rows), "wins": w, "losses": l,
            "ties": sum(row["outcome"] == "TIE" for row in rows),
            "win_rate": w / n * 100 if n else None,
            "win_rate_ci95": ci,
            "net_pnl": sum(float(row["pnl"]) for row in rows),
        }

    return {
        "closed": len(closed), "wins": len(wins), "losses": len(losses),
        "ties": len(ties), "decided": decided, "win_rate": win_rate,
        "win_rate_ci95": interval, "net_pnl": net_pnl,
        "total_stake": total_stake,
        "roi_pct": net_pnl / total_stake * 100 if total_stake else None,
        "profit_factor": gross_profit / gross_loss if gross_loss else None,
        "expectancy_per_trade": net_pnl / len(closed) if closed else None,
        "average_payout": avg_payout, "break_even_win_rate": breakeven,
        "reliability": reliability, "by_symbol": by_symbol,
    }
