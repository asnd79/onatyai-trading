"""Safe, session-scoped OTC paper-trading simulator. Never connects to a broker."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from math import isfinite
from uuid import uuid4

OTC_PREFIX = "po."
OTC_SUFFIX = "_otc"


def is_pocket_option_otc(symbol: str) -> bool:
    value = str(symbol or "").strip()
    return value.startswith(OTC_PREFIX) and value.lower().endswith(OTC_SUFFIX)


def new_paper_account(initial_balance: float = 1000.0) -> dict:
    if isinstance(initial_balance, bool):
        raise ValueError("Initial virtual balance must be a finite positive number.")
    try:
        initial_balance = float(initial_balance)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Initial virtual balance must be a finite positive number.") from exc
    if not isfinite(initial_balance) or initial_balance <= 0:
        raise ValueError("Initial virtual balance must be a finite positive number.")
    return {
        "schema_version": 3, "initial_balance": float(initial_balance), "balance": float(initial_balance),
        "equity_peak": float(initial_balance), "day_start_balance": float(initial_balance),
        "day": datetime.now(timezone.utc).date().isoformat(), "trades": [],
        "seen_snapshots": [], "loss_streak": 0, "paused": False,
        "pause_reason": "", "risk_percent": 1.0, "last_cycle_at": "",
    }


PAPER_ACCOUNT_SCHEMA_VERSION = 3


def migrate_paper_account(account: dict) -> dict:
    """Migrate legacy virtual-account state without silently resetting user data."""
    if not isinstance(account, dict):
        raise ValueError("Paper account state must be a mapping; automatic mode remains disabled.")
    version = account.get("schema_version", 1)
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise ValueError("Paper account schema version is invalid; automatic mode remains disabled.")
    if version > PAPER_ACCOUNT_SCHEMA_VERSION:
        raise ValueError("Paper account was created by a newer app version; do not overwrite it.")

    migrated = deepcopy(account)
    if "balance" not in migrated:
        raise ValueError("Paper account balance is missing; original state was preserved.")
    initial = migrated.get("initial_balance", migrated.get("balance"))
    if isinstance(initial, bool):
        raise ValueError("Paper account initial balance is invalid; original state was preserved.")
    try:
        initial = float(initial)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Paper account initial balance is invalid; original state was preserved.") from exc
    if not isfinite(initial) or initial <= 0:
        raise ValueError("Paper account initial balance is invalid; original state was preserved.")

    defaults = {
        "initial_balance": initial,
        "balance": migrated["balance"],
        "equity_peak": initial,
        "day_start_balance": migrated["balance"],
        "day": datetime.now(timezone.utc).date().isoformat(),
        "trades": [],
        "seen_snapshots": [],
        "loss_streak": 0,
        "paused": False,
        "pause_reason": "",
        "risk_percent": 1.0,
        "last_cycle_at": "",
    }
    for key, default in defaults.items():
        migrated.setdefault(key, default)

    for key, allow_zero in (("balance", True), ("equity_peak", False), ("day_start_balance", True)):
        value = migrated.get(key)
        if isinstance(value, bool):
            raise ValueError(f"Paper account {key} is invalid; original state was preserved.")
        try:
            value = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Paper account {key} is invalid; original state was preserved.") from exc
        if not isfinite(value) or (value < 0 if allow_zero else value <= 0):
            raise ValueError(f"Paper account {key} is invalid; original state was preserved.")
        migrated[key] = value

    trades = migrated.get("trades")
    if not isinstance(trades, list) or any(not isinstance(trade, dict) for trade in trades):
        raise ValueError("Paper trade history is malformed; original state was preserved.")
    seen_trade_ids = set()
    for trade in trades:
        status = trade.get("status")
        if status not in {"OPEN", "CLOSED"}:
            raise ValueError("Paper trade status is invalid; original state was preserved.")

        trade_id = trade.get("id")
        if trade_id is not None:
            if not isinstance(trade_id, str) or not trade_id.strip() or trade_id in seen_trade_ids:
                raise ValueError("Paper trade identifier is invalid or duplicated; original state was preserved.")
            seen_trade_ids.add(trade_id)

        decision = trade.get("decision")
        if decision is not None and decision not in {"CALL", "PUT"}:
            raise ValueError("Paper trade direction is invalid; original state was preserved.")

        for field in ("entry_price", "stake", "risk_percent", "payout_rate", "exit_price", "pnl"):
            if field not in trade or trade[field] is None:
                continue
            value = trade[field]
            if isinstance(value, bool):
                raise ValueError(f"Paper trade {field} is invalid; original state was preserved.")
            try:
                value = float(value)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"Paper trade {field} is invalid; original state was preserved.") from exc
            if not isfinite(value):
                raise ValueError(f"Paper trade {field} is invalid; original state was preserved.")
            if field in {"entry_price", "stake", "exit_price"} and value <= 0:
                raise ValueError(f"Paper trade {field} must be positive; original state was preserved.")
            if field == "risk_percent" and not 0 < value <= 1:
                raise ValueError("Paper trade risk_percent is outside the supported range; original state was preserved.")
            if field == "payout_rate":
                if not 0 < value <= 100:
                    raise ValueError("Paper trade payout_rate is outside the supported range; original state was preserved.")
                value = value / 100.0 if value > 1 else value
            trade[field] = value

        for field in ("entry_time", "exit_time"):
            timestamp = trade.get(field)
            if timestamp:
                try:
                    parsed_timestamp = _parse_time(str(timestamp))
                except (TypeError, ValueError, OverflowError) as exc:
                    raise ValueError(f"Paper trade {field} is invalid; original state was preserved.") from exc
                # Schema v1/v2 stored candle-open timestamps although the entry/exit
                # prices were completed-candle closes. Shift both to the actual close.
                if version < 3:
                    trade[field] = (parsed_timestamp + timedelta(seconds=60)).isoformat()

        if status == "CLOSED" and trade.get("outcome") not in {"WIN", "LOSS", "TIE"}:
            raise ValueError("Closed paper trade outcome is invalid; original state was preserved.")
        if status == "OPEN" and trade.get("outcome", "PENDING") != "PENDING":
            raise ValueError("Open paper trade outcome is invalid; original state was preserved.")

        trade.setdefault("payout_source", "legacy/unknown")
        trade.setdefault("payout_observed_at", None)

    seen = migrated.get("seen_snapshots")
    if not isinstance(seen, list) or any(not isinstance(item, str) for item in seen):
        seen = []
    if not seen:
        seen = [
            f"{trade.get('symbol')}|{trade.get('entry_time')}"
            for trade in trades
            if trade.get("symbol") and trade.get("entry_time")
        ]
    migrated["seen_snapshots"] = list(dict.fromkeys(seen))[-500:]

    loss_streak = migrated.get("loss_streak", 0)
    if isinstance(loss_streak, bool) or not isinstance(loss_streak, int) or loss_streak < 0:
        raise ValueError("Paper account loss streak is invalid; original state was preserved.")
    migrated["loss_streak"] = loss_streak
    if not isinstance(migrated.get("paused"), bool):
        raise ValueError("Paper account pause state is invalid; original state was preserved.")
    migrated["pause_reason"] = str(migrated.get("pause_reason") or "")
    migrated["last_cycle_at"] = str(migrated.get("last_cycle_at") or "")
    migrated["schema_version"] = PAPER_ACCOUNT_SCHEMA_VERSION
    return migrated


def normalize_payout_rate(value) -> float | None:
    """Normalize a provider payout to a fraction; reject missing or implausible values."""
    if isinstance(value, dict):
        if value.get("active") is False:
            return None
        value = value.get("value", value.get("payout", value.get("percentage")))
    if isinstance(value, bool):
        return None
    try:
        payout = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not isfinite(payout) or not 0 < payout <= 100:
        return None
    return payout / 100.0 if payout > 1 else payout


def adaptive_risk_percent(account: dict) -> float:
    """Conservative sizing: 0.25%-1.0%; increases require 20 resolved trades."""
    balance = float(account["balance"])
    peak = max(float(account["equity_peak"]), float(account["initial_balance"]))
    drawdown = max(0.0, (peak - balance) / peak) if peak else 0.0
    resolved = [t for t in account["trades"] if t["status"] == "CLOSED"]
    wins = sum(t["outcome"] == "WIN" for t in resolved)
    win_rate = wins / len(resolved) if resolved else 0.0
    streak = int(account.get("loss_streak", 0))
    if drawdown >= 0.05 or streak >= 3:
        return 0.25
    if drawdown >= 0.03 or streak >= 2:
        return 0.35
    if len(resolved) >= 20 and win_rate >= 0.60 and drawdown < 0.01:
        return 1.0
    if len(resolved) >= 8 and win_rate < 0.45:
        return 0.5
    return 0.75 if drawdown >= 0.01 else 1.0


def _refresh_daily_guard(account: dict) -> None:
    today = datetime.now(timezone.utc).date().isoformat()
    if account.get("day") != today:
        account["day"] = today
        account["day_start_balance"] = float(account["balance"])
        account["paused"] = False
        account["pause_reason"] = ""


def risk_status(account: dict) -> dict:
    _refresh_daily_guard(account)
    day_start = float(account["day_start_balance"])
    daily_loss = max(0.0, (day_start - float(account["balance"])) / day_start) if day_start else 0.0
    open_count = sum(t["status"] == "OPEN" for t in account["trades"])
    if daily_loss >= 0.03:
        account["paused"] = True
        account["pause_reason"] = "Daily virtual loss limit (3%) reached."
    if int(account.get("loss_streak", 0)) >= 3:
        account["paused"] = True
        account["pause_reason"] = "Three consecutive virtual losses; safety pause."
    return {
        "daily_loss_pct": daily_loss * 100, "open_trades": open_count,
        "risk_percent": adaptive_risk_percent(account), "paused": bool(account["paused"]),
        "pause_reason": account.get("pause_reason", ""),
    }


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Candle timestamp must be timezone-aware.")
    return parsed.astimezone(timezone.utc)


def settle_due_trades(account: dict, symbol_prices: dict[str, dict]) -> int:
    """Settle only at the exact one-minute expiry close; never substitute a later candle."""
    settled = 0
    for trade in account.get("trades", []):
        if not isinstance(trade, dict) or trade.get("status") != "OPEN":
            continue
        quote = symbol_prices.get(trade.get("symbol")) if isinstance(symbol_prices, dict) else None
        if not isinstance(quote, dict):
            continue
        if trade.get("decision") not in {"CALL", "PUT"}:
            continue
        try:
            entry_time = _parse_time(trade["entry_time"])
            target_exit_time = entry_time + timedelta(minutes=1)
            if "candles" in quote:
                candidates = quote.get("candles")
                if not isinstance(candidates, list):
                    continue
                expiry_candle = next(
                    (
                        candle for candle in candidates
                        if isinstance(candle, dict)
                        and candle.get("observed_at")
                        and _parse_time(str(candle["observed_at"])) == target_exit_time
                    ),
                    None,
                )
                if expiry_candle is None or expiry_candle.get("close") is None:
                    continue
                exit_time = target_exit_time
                exit_price = float(expiry_candle["close"])
            else:
                if quote.get("price") is None or not quote.get("observed_at"):
                    continue
                exit_time = _parse_time(str(quote["observed_at"]))
                if exit_time != target_exit_time:
                    continue
                exit_price = float(quote["price"])
            entry_price = float(trade["entry_price"])
            stake = float(trade["stake"])
            payout = float(trade["payout_rate"])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if exit_time != target_exit_time or not all(isfinite(value) for value in (exit_price, entry_price, stake, payout)) or exit_price <= 0 or entry_price <= 0 or stake <= 0 or not 0 < payout <= 1:
            continue
        if trade["decision"] == "CALL":
            outcome = "WIN" if exit_price > entry_price else "LOSS" if exit_price < entry_price else "TIE"
        else:
            outcome = "WIN" if exit_price < entry_price else "LOSS" if exit_price > entry_price else "TIE"
        pnl = stake * payout if outcome == "WIN" else (-stake if outcome == "LOSS" else 0.0)
        account["balance"] = round(float(account["balance"]) + pnl, 8)
        trade.update({"status": "CLOSED", "outcome": outcome, "exit_price": exit_price, "exit_time": exit_time.isoformat(), "pnl": round(pnl, 8)})
        account["equity_peak"] = max(float(account["equity_peak"]), float(account["balance"]))
        account["loss_streak"] = account.get("loss_streak", 0) + 1 if outcome == "LOSS" else 0
        settled += 1
    risk_status(account)
    return settled


def open_paper_trades(account: dict, scan_results: list[dict], *, payout_rate: float | None = None) -> int:
    """Open at most one paper position per unique candle, using a verified payout quote."""
    status = risk_status(account)
    if status["paused"] or status["open_trades"] >= 3:
        return 0
    if not isinstance(account.get("seen_snapshots"), list):
        account["seen_snapshots"] = []
    if not isinstance(account.get("trades"), list):
        return 0
    opened = 0
    open_count = status["open_trades"]
    for row in scan_results:
        if not isinstance(row, dict):
            continue
        symbol, decision = str(row.get("symbol", "")), row.get("decision")
        observed_at, price = row.get("observed_at"), row.get("price")
        if not is_pocket_option_otc(symbol) or decision not in {"CALL", "PUT"} or not observed_at or price is None:
            continue
        snapshot_key = f"{symbol}|{observed_at}"
        if snapshot_key in account["seen_snapshots"]:
            continue
        try:
            entry_price, entry_time = float(price), _parse_time(str(observed_at))
        except (TypeError, ValueError, OverflowError):
            continue
        if not isfinite(entry_price) or entry_price <= 0:
            continue
        effective_payout = normalize_payout_rate(row.get("payout_rate"))
        if effective_payout is None and payout_rate is not None:
            effective_payout = normalize_payout_rate(payout_rate)
        if effective_payout is None:
            continue
        risk_pct = adaptive_risk_percent(account)
        stake = round(float(account["balance"]) * risk_pct / 100.0, 2)
        if stake <= 0 or stake > float(account["balance"]) * 0.015:
            continue
        account["trades"].insert(0, {
            "id": str(uuid4()), "symbol": symbol, "decision": decision,
            "entry_price": entry_price, "entry_time": entry_time.isoformat(),
            "stake": stake, "risk_percent": risk_pct, "payout_rate": effective_payout,
            "payout_source": str(row.get("payout_source") or ("explicit test fallback" if payout_rate is not None else "unknown")),
            "payout_observed_at": row.get("payout_observed_at"),
            "status": "OPEN", "outcome": "PENDING", "exit_price": None,
            "exit_time": "", "pnl": 0.0, "reason": str(row.get("reason", "")),
            "signal_confidence_index": (row.get("signal_confidence") or {}).get("index"),
            "signal_confidence_label": (row.get("signal_confidence") or {}).get("label"),
            "signal_confidence_basis": (row.get("signal_confidence") or {}).get("basis"),
            "signal_rules_version": (row.get("diagnostics") or {}).get("rules_version"),
            "signal_context": (row.get("signal_confidence") or {}).get("context", {}),
            "signal_features_at_entry": {key: (row.get("features") or {}).get(key) for key in ("sma_5", "sma_20", "change_5m_pct", "rsi_14", "change_1m_pct", "range_14_pct")},
        })
        account["seen_snapshots"].append(snapshot_key)
        opened += 1
        open_count += 1
        if open_count >= 3:
            break
    account["seen_snapshots"] = account["seen_snapshots"][-500:]
    risk_status(account)
    return opened


def account_summary(account: dict) -> dict:
    risk = risk_status(account)
    closed = [t for t in account["trades"] if t["status"] == "CLOSED"]
    wins = sum(t["outcome"] == "WIN" for t in closed)
    losses = sum(t["outcome"] == "LOSS" for t in closed)
    ties = sum(t["outcome"] == "TIE" for t in closed)
    return {
        **risk, "balance": float(account["balance"]),
        "net_pnl": round(float(account["balance"]) - float(account["initial_balance"]), 2),
        "closed": len(closed), "wins": wins, "losses": losses, "ties": ties,
        "win_rate": (wins / (wins + losses) * 100) if wins + losses else None,
        "open": risk["open_trades"],
    }
