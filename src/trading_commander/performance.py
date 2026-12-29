"""Evidence-based statistics for closed virtual trades; no predictive claims."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from math import sqrt


def wilson_interval(wins: int, losses: int, z: float = 1.959963984540054) -> tuple[float, float] | None:
    n = int(wins) + int(losses)
    if wins < 0 or losses < 0:
        raise ValueError("Wins and losses cannot be negative.")
    if n == 0:
        return None
    p = wins / n
    z2 = z * z
    denom = 1 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    margin = z * sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return max(0.0, (center - margin) * 100), min(100.0, (center + margin) * 100)


def _chronological(trades: list[dict]) -> list[dict]:
    """Order newest-first account history by exit timestamp when available."""
    indexed = list(enumerate(trades))
    parsed = []
    for index, trade in indexed:
        value = trade.get("exit_time") or trade.get("entry_time")
        if not value:
            parsed = []
            break
        try:
            stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if stamp.tzinfo is None or stamp.utcoffset() is None:
                parsed = []
                break
            parsed.append((stamp.timestamp(), index, trade))
        except (TypeError, ValueError, OverflowError, OSError):
            parsed = []
            break
    if parsed and len(parsed) == len(indexed):
        return [item[2] for item in sorted(parsed, key=lambda item: (item[0], item[1]))]
    # The paper account inserts newest trades at index zero.
    return list(reversed(trades))


def performance_summary(trades: list[dict]) -> dict:
    """Summarize realized outcomes and payout economics without predictive claims."""
    closed = [t for t in trades if t.get("status") == "CLOSED"
              and t.get("outcome") in {"WIN", "LOSS", "TIE"}
              and t.get("pnl") is not None and t.get("stake") is not None]
    wins = [t for t in closed if t["outcome"] == "WIN"]
    losses = [t for t in closed if t["outcome"] == "LOSS"]
    ties = [t for t in closed if t["outcome"] == "TIE"]
    decided = len(wins) + len(losses)
    pnls = [float(t["pnl"]) for t in closed]
    stakes = [float(t["stake"]) for t in closed]
    net = sum(pnls)
    total_stake = sum(stakes)
    gross_profit = sum(max(0.0, p) for p in pnls)
    gross_loss = sum(-min(0.0, p) for p in pnls)
    payouts = [float(t["payout_rate"]) for t in closed if t.get("payout_rate") is not None]
    payout_stakes = [float(t["stake"]) for t in closed if t.get("payout_rate") is not None]
    avg_payout = sum(payouts) / len(payouts) if payouts else None
    weighted_payout = (
        sum(float(t["stake"]) * float(t["payout_rate"]) for t in closed
            if t.get("payout_rate") is not None) / sum(payout_stakes)
        if payout_stakes and sum(payout_stakes) > 0 else None
    )
    breakeven = 100 / (1 + weighted_payout) if weighted_payout is not None and weighted_payout > 0 else None
    average_win_pnl = sum(float(t["pnl"]) for t in wins) / len(wins) if wins else None
    average_loss_pnl = sum(float(t["pnl"]) for t in losses) / len(losses) if losses else None
    win_stake = sum(float(t["stake"]) for t in wins)
    loss_stake = sum(float(t["stake"]) for t in losses)
    average_win_return_pct = (
        sum(float(t["pnl"]) for t in wins) / win_stake * 100 if win_stake else None
    )
    average_loss_return_pct = (
        sum(float(t["pnl"]) for t in losses) / loss_stake * 100 if loss_stake else None
    )
    ci = wilson_interval(len(wins), len(losses))
    win_rate = len(wins) / decided * 100 if decided else None
    if decided < 30:
        reliability = "عينة صغيرة جداً؛ النسبة وصفية ولا تثبت وجود أفضلية."
    elif ci and breakeven is not None and ci[0] > breakeven:
        reliability = "نتيجة أولية مشجعة فقط؛ يلزم استمرار الاختبار الأمامي."
    elif ci and breakeven is not None and ci[1] < breakeven:
        reliability = "الأداء المرصود أدنى من معدل التعادل التقديري."
    else:
        reliability = "لا توجد أدلة إحصائية كافية لإثبات أفضلية على معدل التعادل."

    groups = defaultdict(list)
    for trade in closed:
        groups[str(trade.get("symbol", "UNKNOWN"))].append(trade)
    by_symbol = {}
    for symbol, rows in sorted(groups.items()):
        w = sum(t["outcome"] == "WIN" for t in rows)
        l = sum(t["outcome"] == "LOSS" for t in rows)
        n = w + l
        symbol_wins = [t for t in rows if t["outcome"] == "WIN"]
        symbol_losses = [t for t in rows if t["outcome"] == "LOSS"]
        by_symbol[symbol] = {
            "closed": len(rows), "wins": w, "losses": l,
            "ties": sum(t["outcome"] == "TIE" for t in rows),
            "win_rate": w / n * 100 if n else None,
            "win_rate_ci95": wilson_interval(w, l),
            "net_pnl": sum(float(t["pnl"]) for t in rows),
            "average_win_pnl": (
                sum(float(t["pnl"]) for t in symbol_wins) / len(symbol_wins)
                if symbol_wins else None
            ),
            "average_loss_pnl": (
                sum(float(t["pnl"]) for t in symbol_losses) / len(symbol_losses)
                if symbol_losses else None
            ),
        }

    chronological = _chronological(closed)
    current_streak = 0
    max_loss_streak = 0
    for trade in chronological:
        if trade["outcome"] == "LOSS":
            current_streak += 1
            max_loss_streak = max(max_loss_streak, current_streak)
        elif trade["outcome"] in {"WIN", "TIE"}:
            current_streak = 0

    return {
        "closed": len(closed), "wins": len(wins), "losses": len(losses),
        "ties": len(ties), "decided": decided, "win_rate": win_rate,
        "win_rate_ci95": ci, "net_pnl": net, "total_stake": total_stake,
        "gross_profit": gross_profit, "gross_loss": gross_loss,
        "roi_pct": net / total_stake * 100 if total_stake else None,
        "profit_factor": gross_profit / gross_loss if gross_loss else None,
        "expectancy_per_trade": net / len(closed) if closed else None,
        "average_win_pnl": average_win_pnl, "average_loss_pnl": average_loss_pnl,
        "average_win_return_pct": average_win_return_pct,
        "average_loss_return_pct": average_loss_return_pct,
        "average_payout": avg_payout,
        "payout_coverage_pct": len(payouts) / len(closed) * 100 if closed else None,
        "weighted_average_payout": weighted_payout,
        "break_even_win_rate": breakeven,
        "max_consecutive_losses": max_loss_streak,
        "reliability": reliability, "by_symbol": by_symbol,
    }
