"""Evidence-based statistics, stake diagnostics, and settlement audit."""
from __future__ import annotations
from collections import defaultdict
from datetime import datetime
from math import isfinite, sqrt

def wilson_interval(wins: int, losses: int, z: float = 1.959963984540054):
    n = int(wins) + int(losses)
    if wins < 0 or losses < 0: raise ValueError("Wins and losses cannot be negative.")
    if n == 0: return None
    p = wins / n; z2 = z * z; denom = 1 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    margin = z * sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return max(0.0, (center - margin) * 100), min(100.0, (center + margin) * 100)

def _chronological(trades):
    indexed = list(enumerate(trades)); parsed = []
    for index, trade in indexed:
        value = trade.get("exit_time") or trade.get("entry_time")
        if not value: parsed = []; break
        try:
            stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if stamp.tzinfo is None or stamp.utcoffset() is None: parsed = []; break
            parsed.append((stamp.timestamp(), index, trade))
        except (TypeError, ValueError, OverflowError, OSError): parsed = []; break
    if parsed and len(parsed) == len(indexed): return [x[2] for x in sorted(parsed, key=lambda x: (x[0], x[1]))]
    return list(reversed(trades))

def _mean(rows, field):
    values = []
    for row in rows:
        try:
            value = float(row[field])
            if isfinite(value): values.append(value)
        except (KeyError, TypeError, ValueError, OverflowError): pass
    return sum(values) / len(values) if values else None

def _settlement_audit(closed, tolerance=1e-6):
    checked = 0; unavailable = 0; mismatches = []
    for trade in closed:
        outcome = trade["outcome"]; stake = float(trade["stake"]); expected = None
        if outcome == "WIN":
            try:
                payout = float(trade["payout_rate"])
                if isfinite(payout) and 0 < payout <= 1: expected = round(stake * payout, 8)
            except (KeyError, TypeError, ValueError, OverflowError): pass
        elif outcome == "LOSS": expected = round(-stake, 8)
        else: expected = 0.0
        if expected is None: unavailable += 1; continue
        checked += 1; recorded = float(trade["pnl"]); delta = round(recorded - expected, 8)
        if abs(delta) > tolerance:
            mismatches.append({"id": str(trade.get("id") or ""), "symbol": str(trade.get("symbol") or "UNKNOWN"),
                "outcome": outcome, "recorded_pnl": recorded, "expected_pnl": expected, "difference": delta})
    return {"checked": checked, "consistent": checked - len(mismatches), "unavailable": unavailable,
        "mismatch_count": len(mismatches), "mismatches": mismatches[:50], "tolerance": tolerance}

def confidence_calibration_summary(trades):
    """Descriptive walk-forward outcome audit grouped by the confidence index stored at entry."""
    buckets = [(0, 49.999, "0–49"), (50, 59.999, "50–59"), (60, 69.999, "60–69"),
               (70, 79.999, "70–79"), (80, 89.999, "80–89"), (90, 100, "90–100")]
    rows = []
    for lower, upper, label in buckets:
        sample = []
        for trade in trades:
            if trade.get("status") != "CLOSED" or trade.get("outcome") not in {"WIN", "LOSS"}:
                continue
            try:
                score = float(trade.get("signal_confidence_index"))
                if isfinite(score) and lower <= score <= upper:
                    sample.append(trade)
            except (TypeError, ValueError, OverflowError):
                continue
        wins = sum(t.get("outcome") == "WIN" for t in sample)
        losses = len(sample) - wins
        interval = wilson_interval(wins, losses)
        pnl = sum(float(t.get("pnl") or 0) for t in sample)
        stake = sum(float(t.get("stake") or 0) for t in sample)
        rows.append({
            "confidence_band": label, "closed_decisions": len(sample),
            "wins": wins, "losses": losses,
            "win_rate_pct": round(wins / len(sample) * 100, 1) if sample else None,
            "wilson_95_lower_pct": round(interval[0], 1) if interval else None,
            "wilson_95_upper_pct": round(interval[1], 1) if interval else None,
            "net_pnl": round(pnl, 2),
            "roi_pct": round(pnl / stake * 100, 2) if stake else None,
        })
    scored = sum(row["closed_decisions"] for row in rows)
    return {
        "rows": rows, "scored_closed_decisions": scored,
        "unscored_closed_decisions": sum(
            1 for t in trades if t.get("status") == "CLOSED"
            and t.get("outcome") in {"WIN", "LOSS"}
            and t.get("signal_confidence_index") is None
        ),
        "minimum_recommended_sample_per_band": 30,
        "note": "Historical descriptive audit only. Confidence is stored at entry; this report does not prove predictive calibration or profitability.",
    }


def performance_summary(trades):
    closed = [t for t in trades if t.get("status") == "CLOSED" and t.get("outcome") in {"WIN","LOSS","TIE"} and t.get("pnl") is not None and t.get("stake") is not None]
    wins = [t for t in closed if t["outcome"] == "WIN"]; losses = [t for t in closed if t["outcome"] == "LOSS"]; ties = [t for t in closed if t["outcome"] == "TIE"]
    decided = len(wins) + len(losses); pnls = [float(t["pnl"]) for t in closed]; stakes = [float(t["stake"]) for t in closed]
    net = sum(pnls); total_stake = sum(stakes); gross_profit = sum(max(0.0,p) for p in pnls); gross_loss = sum(-min(0.0,p) for p in pnls)
    payout_rows = [t for t in closed if t.get("payout_rate") is not None]
    payouts = [float(t["payout_rate"]) for t in payout_rows]; payout_stakes = [float(t["stake"]) for t in payout_rows]
    avg_payout = sum(payouts)/len(payouts) if payouts else None
    weighted_payout = sum(float(t["stake"])*float(t["payout_rate"]) for t in payout_rows)/sum(payout_stakes) if payout_stakes and sum(payout_stakes)>0 else None
    breakeven = 100/(1+weighted_payout) if weighted_payout is not None and weighted_payout>0 else None
    avg_win_stake = _mean(wins,"stake"); avg_loss_stake = _mean(losses,"stake")
    stake_ratio = avg_loss_stake/avg_win_stake if avg_win_stake is not None and avg_win_stake>0 and avg_loss_stake is not None else None
    win_stake = sum(float(t["stake"]) for t in wins); loss_stake = sum(float(t["stake"]) for t in losses)
    ci = wilson_interval(len(wins),len(losses)); win_rate = len(wins)/decided*100 if decided else None
    if decided < 30: reliability = "عينة صغيرة جداً؛ النسبة وصفية ولا تثبت وجود أفضلية."
    elif ci and breakeven is not None and ci[0] > breakeven: reliability = "نتيجة أولية مشجعة فقط؛ يلزم استمرار الاختبار الأمامي."
    elif ci and breakeven is not None and ci[1] < breakeven: reliability = "الأداء المرصود أدنى من معدل التعادل التقديري."
    else: reliability = "لا توجد أدلة إحصائية كافية لإثبات أفضلية على معدل التعادل."
    groups = defaultdict(list)
    for trade in closed: groups[str(trade.get("symbol","UNKNOWN"))].append(trade)
    by_symbol = {}
    for symbol, rows in sorted(groups.items()):
        sw = [t for t in rows if t["outcome"]=="WIN"]; sl = [t for t in rows if t["outcome"]=="LOSS"]; w=len(sw); l=len(sl); n=w+l
        aw=_mean(sw,"stake"); al=_mean(sl,"stake")
        by_symbol[symbol] = {"closed":len(rows),"wins":w,"losses":l,"ties":sum(t["outcome"]=="TIE" for t in rows),
            "win_rate":w/n*100 if n else None,"win_rate_ci95":wilson_interval(w,l),"net_pnl":sum(float(t["pnl"]) for t in rows),
            "average_win_pnl":_mean(sw,"pnl"),"average_loss_pnl":_mean(sl,"pnl"),"average_win_stake":aw,"average_loss_stake":al,
            "loss_to_win_stake_ratio":al/aw if aw is not None and aw>0 and al is not None else None,
            "average_win_risk_percent":_mean(sw,"risk_percent"),"average_loss_risk_percent":_mean(sl,"risk_percent")}
    current_streak=0; max_loss_streak=0
    for trade in _chronological(closed):
        if trade["outcome"]=="LOSS": current_streak+=1; max_loss_streak=max(max_loss_streak,current_streak)
        elif trade["outcome"] in {"WIN","TIE"}: current_streak=0
    audit = _settlement_audit(closed)
    return {"closed":len(closed),"wins":len(wins),"losses":len(losses),"ties":len(ties),"decided":decided,"win_rate":win_rate,
        "win_rate_ci95":ci,"net_pnl":net,"total_stake":total_stake,"gross_profit":gross_profit,"gross_loss":gross_loss,
        "roi_pct":net/total_stake*100 if total_stake else None,"profit_factor":gross_profit/gross_loss if gross_loss else None,
        "expectancy_per_trade":net/len(closed) if closed else None,
        "average_win_pnl":_mean(wins,"pnl"),"average_loss_pnl":_mean(losses,"pnl"),
        "average_win_stake":avg_win_stake,"average_loss_stake":avg_loss_stake,"loss_to_win_stake_ratio":stake_ratio,
        "average_win_risk_percent":_mean(wins,"risk_percent"),"average_loss_risk_percent":_mean(losses,"risk_percent"),
        "average_win_return_pct":sum(float(t["pnl"]) for t in wins)/win_stake*100 if win_stake else None,
        "average_loss_return_pct":sum(float(t["pnl"]) for t in losses)/loss_stake*100 if loss_stake else None,
        "average_payout":avg_payout,"payout_coverage_pct":len(payouts)/len(closed)*100 if closed else None,
        "weighted_average_payout":weighted_payout,"break_even_win_rate":breakeven,"max_consecutive_losses":max_loss_streak,
        "settlement_audit":audit,"reliability":reliability,"by_symbol":by_symbol,
        "confidence_calibration": confidence_calibration_summary(trades)}
