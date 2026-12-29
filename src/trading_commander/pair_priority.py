"""Historical payout-aware pair ordering for one-request-per-cycle AUTO scans."""
from __future__ import annotations
from collections import defaultdict
from math import isfinite
from trading_commander.performance import wilson_interval

def _number(value):
    if isinstance(value, bool): return None
    try: number = float(value)
    except (TypeError, ValueError, OverflowError): return None
    return number if isfinite(number) else None

def rank_selected_pairs(symbols: list[str], trades: list[dict], *, min_decisions: int = 8, min_payout_coverage: float = 0.80) -> dict:
    """Rank only mature closed-trade evidence; keep unproven pairs in exploration."""
    unique = list(dict.fromkeys(str(s).strip() for s in symbols if str(s).strip()))
    grouped = defaultdict(list)
    selected = set(unique)
    for trade in trades if isinstance(trades, list) else []:
        if not isinstance(trade, dict) or trade.get("status") != "CLOSED": continue
        symbol = str(trade.get("symbol") or "")
        if symbol in selected and trade.get("outcome") in {"WIN", "LOSS"}: grouped[symbol].append(trade)
    rows = []
    for original_index, symbol in enumerate(unique):
        decisions = grouped.get(symbol, [])
        wins = sum(t.get("outcome") == "WIN" for t in decisions)
        losses = sum(t.get("outcome") == "LOSS" for t in decisions)
        n = wins + losses
        interval = wilson_interval(wins, losses)
        win_rate = wins / n * 100 if n else None
        payout_rows = []
        for trade in decisions:
            stake, payout = _number(trade.get("stake")), _number(trade.get("payout_rate"))
            if stake is not None and stake > 0 and payout is not None and 0 < payout <= 1:
                payout_rows.append((stake, payout, _number(trade.get("pnl")) or 0.0))
        payout_stake = sum(item[0] for item in payout_rows)
        decided_stake = sum(stake for t in decisions if (stake := _number(t.get("stake"))) is not None and stake > 0)
        coverage = payout_stake / decided_stake if decided_stake else 0.0
        weighted_payout = sum(s * p for s, p, _ in payout_rows) / payout_stake if payout_stake else None
        break_even = 100 / (1 + weighted_payout) if weighted_payout is not None else None
        lower = interval[0] if interval else None
        edge = lower - break_even if lower is not None and break_even is not None else None
        net_pnl = sum(_number(t.get("pnl")) or 0.0 for t in decisions)
        net_roi = net_pnl / decided_stake * 100 if decided_stake else None
        ready = n >= min_decisions and coverage >= min_payout_coverage and edge is not None
        rows.append({"symbol": symbol, "closed_decisions": n, "wins": wins, "losses": losses,
            "win_rate_pct": win_rate, "wilson_lower_pct": lower, "payout_coverage_pct": coverage * 100,
            "break_even_pct": break_even, "conservative_edge_pct": edge, "net_roi_pct": net_roi,
            "status": "RANKED" if ready else "EXPLORATION", "_eligible": ready, "_index": original_index})
    rows.sort(key=lambda r: (0 if r["_eligible"] else 1,
        -(r["conservative_edge_pct"] if r["_eligible"] else 0.0),
        -(r["net_roi_pct"] if r["_eligible"] and r["net_roi_pct"] is not None else 0.0), r["_index"]))
    for rank, row in enumerate(rows, 1):
        row["priority"] = rank
        row.pop("_eligible"); row.pop("_index")
    return {"ordered_symbols": [r["symbol"] for r in rows], "rows": rows,
        "ranked_count": sum(r["status"] == "RANKED" for r in rows),
        "exploration_count": sum(r["status"] == "EXPLORATION" for r in rows), "min_decisions": min_decisions}