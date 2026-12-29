from datetime import datetime, timedelta, timezone

import pytest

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
        {"symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1, "observed_at": now.isoformat(), "payout_rate": 0.92},
        {"symbol": "po.GBPUSD_otc", "decision": "PUT", "price": 1.2, "observed_at": now.isoformat(), "payout_rate": 0.91},
    ]
    assert open_paper_trades(account, rows) == 2
    assert open_paper_trades(account, rows) == 0
    assert len([t for t in account["trades"] if t["status"] == "OPEN"]) == 2


def test_trade_settles_only_on_newer_candle_and_calculates_payout():
    account = new_paper_account(1000)
    entry = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1,
        "observed_at": entry.isoformat(), "payout_rate": 0.8,
    }])
    assert settle_due_trades(account, {"po.EURUSD_otc": {"price": 1.11, "observed_at": entry.isoformat()}}) == 0
    later = entry + timedelta(minutes=1)
    assert settle_due_trades(account, {"po.EURUSD_otc": {"price": 1.11, "observed_at": later.isoformat()}}) == 1
    assert settle_due_trades(account, {"po.EURUSD_otc": {"price": 1.11, "observed_at": later.isoformat()}}) == 0
    trade = account["trades"][0]
    assert trade["outcome"] == "WIN"
    assert trade["pnl"] > 0


def test_open_trade_captures_payout_provenance():
    account = new_paper_account()
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    row = {
        "symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1,
        "observed_at": now.isoformat(), "payout_rate": 92,
        "payout_source": "OTCFeed public catalogue",
        "payout_observed_at": now.isoformat(),
    }
    assert open_paper_trades(account, [row]) == 1
    trade = account["trades"][0]
    assert trade["payout_rate"] == pytest.approx(0.92)
    assert trade["payout_source"] == "OTCFeed public catalogue"
    assert trade["payout_observed_at"] == now.isoformat()


def test_three_loss_pause_and_adaptive_risk():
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


@pytest.mark.parametrize("bad_balance", [0, -1, float("nan"), float("inf"), True, "not-money"])
def test_new_account_rejects_non_finite_or_invalid_balance(bad_balance):
    with pytest.raises(ValueError, match="finite positive"):
        new_paper_account(bad_balance)


@pytest.mark.parametrize("bad_payout", [True, False, float("nan"), float("inf"), float("-inf"), "invalid"])
def test_payout_normalizer_rejects_boolean_and_non_finite_values(bad_payout):
    from trading_commander.paper_trading import normalize_payout_rate
    assert normalize_payout_rate(bad_payout) is None


@pytest.mark.parametrize("bad_price", [float("nan"), float("inf"), -1])
def test_settlement_ignores_invalid_non_finite_exit_quotes(bad_price):
    account = new_paper_account()
    entry = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1,
        "observed_at": entry.isoformat(), "payout_rate": 0.92,
    }])
    bad_quote = {"price": bad_price, "observed_at": (entry + timedelta(minutes=1)).isoformat()}
    assert settle_due_trades(account, {"po.EURUSD_otc": bad_quote}) == 0
    assert account["trades"][0]["status"] == "OPEN"


def test_settlement_continues_for_open_positions_after_daily_pause():
    account = new_paper_account()
    entry = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1,
        "observed_at": entry.isoformat(), "payout_rate": 0.92,
    }])
    account["paused"] = True
    account["pause_reason"] = "daily risk guard"
    later = entry + timedelta(minutes=1)
    assert settle_due_trades(account, {"po.EURUSD_otc": {"price": 1.11, "observed_at": later.isoformat()}}) == 1
    assert account["trades"][0]["status"] == "CLOSED"
