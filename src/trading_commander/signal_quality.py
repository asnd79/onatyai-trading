"""Descriptive signal-quality diagnostics over settled paper trades only.

This module never changes signal decisions. Group differences are exploratory,
not causal effects or calibrated probabilities.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from math import isfinite

from trading_commander.performance import wilson_interval

VALID = {"WIN", "LOSS"}


def _closed_decisions(trades):
    return [
        row for row in trades
        if isinstance(row, dict)
        and row.get("status") == "CLOSED"
        and row.get("outcome") in VALID
        and row.get("pnl") is not None
        and row.get("stake") is not None
    ]


def _metrics(rows):
    wins = sum(row.get("outcome") == "WIN" for row in rows)
    losses = len(rows) - wins
    interval = wilson_interval(wins, losses)
    pnl = sum(float(row.get("pnl") or 0) for row in rows)
    stake = sum(float(row.get("stake") or 0) for row in rows)
    return {
        "decisions": len(rows), "wins": wins, "losses": losses,
        "win_rate_pct": round(wins / len(rows) * 100, 1) if rows else None,
        "wilson_95_lower_pct": round(interval[0], 1) if interval else None,
        "wilson_95_upper_pct": round(interval[1], 1) if interval else None,
        "net_pnl": round(pnl, 2),
        "roi_pct": round(pnl / stake * 100, 2) if stake > 0 else None,
        "expectancy_per_trade": round(pnl / len(rows), 4) if rows else None,
    }


def _entry_feature(row, name):
    features = row.get("signal_features_at_entry") or {}
    context = row.get("signal_context") or {}
    if name == "market_regime":
        return context.get("market_regime")
    if name == "timeframe_alignment":
        return context.get("timeframe_alignment")
    if name == "volatility_state":
        return context.get("volatility_state")
    if name == "sma_gap_pct":
        return context.get("sma_gap_pct", (row.get("signal_features_at_entry") or {}).get(name))
    if name == "rsi_zone":
        try:
            rsi = float(features["rsi_14"])
            if not isfinite(rsi):
                return None
            return "oversold_0_30" if rsi < 30 else "low_30_45" if rsi < 45 else "neutral_45_55" if rsi <= 55 else "high_55_70" if rsi <= 70 else "overbought_70_100"
        except (KeyError, TypeError, ValueError, OverflowError):
            return None
    return features.get(name, row.get(name))


def _segment_report(rows, field):
    groups = defaultdict(list)
    for row in rows:
        value = _entry_feature(row, field)
        if value is None or value == "":
            continue
        groups[str(value)].append(row)
    result = []
    for value, sample in sorted(groups.items()):
        result.append({"dimension": field, "segment": value, **_metrics(sample),
                       "evidence": "descriptive" if len(sample) >= 30 else "small_sample"})
    return result


def _indicator_contributions(rows):
    specs = (
        ("change_5m_pct", "5m momentum (direction-adjusted)", 1.0),
        ("change_1m_pct", "1m movement (direction-adjusted)", 1.0),
        ("rsi_14", "RSI (direction-adjusted distance from 50)", 1.0),
        ("sma_gap_pct", "SMA gap (direction-adjusted)", 1.0),
        ("range_14_pct", "14-bar range (not directional)", 0.0),
    )
    output = []
    for key, label, directional in specs:
        values = {"WIN": [], "LOSS": []}
        for row in rows:
            raw = _entry_feature(row, key)
            if raw is None:
                continue
            try:
                value = float(raw)
                if not isfinite(value):
                    continue
                if directional:
                    sign = 1 if row.get("decision") == "CALL" else -1 if row.get("decision") == "PUT" else 0
                    value = (value - 50.0 if key == "rsi_14" else value) * sign
                values[row["outcome"]].append(value)
            except (TypeError, ValueError, OverflowError):
                continue
        mean_win = sum(values["WIN"]) / len(values["WIN"]) if values["WIN"] else None
        mean_loss = sum(values["LOSS"]) / len(values["LOSS"]) if values["LOSS"] else None
        output.append({
            "feature": label, "win_samples": len(values["WIN"]), "loss_samples": len(values["LOSS"]),
            "mean_wins": round(mean_win, 5) if mean_win is not None else None,
            "mean_losses": round(mean_loss, 5) if mean_loss is not None else None,
            "difference_win_minus_loss": round(mean_win - mean_loss, 5) if mean_win is not None and mean_loss is not None else None,
            "interpretation": "exploratory_association_only",
        })
    return output


def _chronological_windows(rows):
    parsed = []
    for index, row in enumerate(rows):
        value = row.get("exit_time") or row.get("entry_time")
        if not value:
            return {"available": False, "reason": "Timezone-aware trade timestamps are required for chronological validation.", "windows": []}
        try:
            stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if stamp.tzinfo is None or stamp.utcoffset() is None:
                raise ValueError
            parsed.append((stamp.timestamp(), index, row))
        except (TypeError, ValueError, OverflowError, OSError):
            return {"available": False, "reason": "Invalid or timezone-naive timestamps; chronological ordering was not guessed.", "windows": []}
    parsed.sort(key=lambda item: (item[0], item[1]))
    ordered = [item[2] for item in parsed]
    if len(ordered) < 3:
        return {"available": False, "reason": "At least three closed decisions are required for chronological windows.", "windows": []}
    chunks = [ordered[i * len(ordered) // 3:(i + 1) * len(ordered) // 3] for i in range(3)]
    windows = []
    for index, chunk in enumerate(chunks, start=1):
        windows.append({"window": f"Chronological period {index}", **_metrics(chunk),
                        "evidence": "descriptive" if len(chunk) >= 30 else "small_sample"})
    return {
        "available": True, "method": "Three chronological, non-overlapping windows; entry-time features and confidence are evaluated against later settled outcomes.",
        "windows": windows,
        "note": "Stability check only. This is not a retrained walk-forward model or proof of out-of-sample predictive skill.",
    }


def analyze_signal_quality(trades):
    """Return regime, pair/direction, feature and temporal diagnostics from closed W/L only."""
    rows = _closed_decisions(trades)
    dimensions = ("symbol", "decision", "market_regime", "timeframe_alignment", "volatility_state", "rsi_zone")
    segments = []
    for dimension in dimensions:
        segments.extend(_segment_report(rows, dimension))
    return {
        "closed_decisions": len(rows),
        "minimum_recommended_segment_sample": 30,
        "segments": segments,
        "indicator_contributions": _indicator_contributions(rows),
        "chronological_validation": _chronological_windows(rows),
        "limitations": (
            "All breakdowns are observational and descriptive. Small samples are unstable; "
            "feature differences do not establish causation. Ties, open trades, invalid outcomes, "
            "and trades without valid P/L or stake are excluded."
        ),
    }
