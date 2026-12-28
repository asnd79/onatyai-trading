from datetime import datetime, timedelta, timezone

from trading_commander.paper_trading import (
    account_summary, adaptive_risk_percent, is_pocket_option_otc,
    new_paper_account, open_paper_trades, risk_status, settle_due_trades,
)


def test_only_pocket_option_otc_symbols_are_allowed():
    assert is_pocket_option_otc("po.EURUSD_otc")
    assert not is_pocket_option_otc("EUR/USD")
    assert not is_pocket_option_otc("po.EURUSD")


def test_opens_only_unique_valid_signal_and_caps_open_positions():
    account = new_paper_account()
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    rows = [
        {"symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1, "observed_at": now.isoformat(), "payout_rate": 0.92},
        {"symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1, "observed_at": now.isoformat()},
        {"symbol": "EUR/USD", "decision": "PUT", "price": 1.2, "observed_at": now.isoformat()},
        {"symbol": "po.GBPUSD_otc", "decision": "NO TRADE", "price": 1.3, "observed_at": now.isoformat()},
    ]
    assert open_paper_trades(account, rows) == 1
    assert open_paper_trades(account, rows) == 0
    assert account["trades"][0]["stake"] <= 10.0


def test_trade_settles_only_on_newer_candle_and_calculates_payout():
    account = new_paper_account(1000)
    entry = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1,
        "observed_at": entry.isoformat(),
    }], payout_rate=0.8)
    assert settle_due_trades(account, {"po.EURUSD_otc": {"price": 1.11, "observed_at": entry.isoformat()}}) == 0
    later = entry + timedelta(minutes=1)
    assert settle_due_trades(account, {"po.EURUSD_otc": {"price": 1.11, "observed_at": later.isoformat()}}) == 1
    trade = account["trades"][0]
    assert trade["outcome"] == "WIN"
    assert trade["pnl"] > 0
    assert account["balance"] > 1000


def test_loss_streak_pauses_and_daily_guard():
    account = new_paper_account()
    account["loss_streak"] = 3
    status = risk_status(account)
    assert status["paused"]
    assert "Three consecutive" in status["pause_reason"]
    assert adaptive_risk_percent(account) == 0.25


def test_account_summary_excludes_open_trades_from_win_rate():
    account = new_paper_account()
    now = datetime.now(timezone.utc)
    open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc", "decision": "PUT", "price": 1.1,
        "observed_at": now.isoformat(), "payout_rate": 0.92,
    }])
    summary = account_summary(account)
    assert summary["open"] == 1
    assert summary["closed"] == 0
    assert summary["win_rate"] is None


def test_three_loss_pause_survives_utc_day_rollover():
    account = new_paper_account()
    account["day"] = "2000-01-01"
    account["loss_streak"] = 3
    status = risk_status(account)
    assert status["paused"]
    assert "Three consecutive" in status["pause_reason"]
    assert account["loss_streak"] == 3


def test_adaptive_risk_does_not_use_open_trade_as_resolved_performance():
    account = new_paper_account()
    now = datetime.now(timezone.utc)
    open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1,
        "observed_at": now.isoformat(), "payout_rate": 0.92,
    }])
    assert adaptive_risk_percent(account) == 1.0
