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


def test_open_paper_trades_skips_non_mapping_rows_and_non_finite_prices():
    account = new_paper_account()
    now = datetime.now(timezone.utc)
    rows = [
        None,
        {"symbol": "po.EURUSD_otc", "decision": "CALL", "price": float("nan"),
         "observed_at": now.isoformat(), "payout_rate": 0.92},
        {"symbol": "po.GBPUSD_otc", "decision": "PUT", "price": float("inf"),
         "observed_at": now.isoformat(), "payout_rate": 0.92},
    ]
    assert open_paper_trades(account, rows) == 0
    assert account["trades"] == []


def test_open_trade_captures_payout_provenance():
    account = new_paper_account()
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    row = {
        "symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1,
        "observed_at": now.isoformat(), "payout_rate": 92,
        "payout_source": "OTCFeed public catalogue",
        "payout_observed_at": None,
    }
    assert open_paper_trades(account, [row]) == 1
    trade = account["trades"][0]
    assert trade["payout_rate"] == pytest.approx(0.92)
    assert trade["payout_source"] == "OTCFeed public catalogue"
    assert trade["payout_observed_at"] is None


def test_settlement_is_idempotent_after_trade_is_closed():
    account = new_paper_account()
    entry = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1,
        "observed_at": entry.isoformat(), "payout_rate": 0.92,
    }])
    later = entry + timedelta(minutes=1)
    quote = {"po.EURUSD_otc": {"price": 1.11, "observed_at": later.isoformat()}}
    assert settle_due_trades(account, quote) == 1
    balance_after_first_settlement = account["balance"]
    assert settle_due_trades(account, quote) == 0
    assert account["balance"] == balance_after_first_settlement


def test_settlement_continues_for_open_positions_after_safety_pause():
    account = new_paper_account()
    entry = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1,
        "observed_at": entry.isoformat(), "payout_rate": 0.92,
    }])
    account["paused"] = True
    later = entry + timedelta(minutes=1)
    assert settle_due_trades(account, {"po.EURUSD_otc": {
        "price": 1.11, "observed_at": later.isoformat()
    }}) == 1


def test_legacy_paper_account_migrates_without_losing_trade_history():
    from trading_commander.paper_trading import migrate_paper_account

    legacy = {
        "initial_balance": 1000.0, "balance": 987.5,
        "equity_peak": 1000.0, "day_start_balance": 995.0,
        "day": "2026-12-28",
        "trades": [{
            "id": "legacy-1", "symbol": "po.EURUSD_otc", "decision": "CALL",
            "entry_time": "2026-12-28T10:00:00+00:00", "status": "OPEN",
            "payout_rate": 0.92, "outcome": "PENDING",
        }],
        "loss_streak": 1, "paused": False,
    }
    migrated = migrate_paper_account(legacy)
    assert migrated["schema_version"] == 3
    assert migrated["balance"] == 987.5
    assert migrated["trades"][0]["id"] == "legacy-1"
    assert migrated["trades"][0]["payout_source"] == "legacy/unknown"
    assert migrated["trades"][0]["payout_observed_at"] is None
    assert migrated["seen_snapshots"] == ["po.EURUSD_otc|2026-12-28T10:01:00+00:00"]
    assert legacy["trades"][0].get("payout_source") is None


def test_paper_account_migration_is_idempotent():
    from trading_commander.paper_trading import migrate_paper_account

    first = migrate_paper_account(new_paper_account(500))
    second = migrate_paper_account(first)
    assert second == first


@pytest.mark.parametrize("bad", [True, float("nan"), float("inf"), 0, -1, "bad"])
def test_paper_account_migration_fails_closed_for_invalid_initial_balance(bad):
    from trading_commander.paper_trading import migrate_paper_account

    with pytest.raises(ValueError, match="original state was preserved"):
        migrate_paper_account({"initial_balance": bad, "balance": 100})


def test_paper_account_migration_rejects_future_schema_without_downgrade():
    from trading_commander.paper_trading import migrate_paper_account

    with pytest.raises(ValueError, match="newer app version"):
        migrate_paper_account({"schema_version": 99, "initial_balance": 100, "balance": 100})


def test_paper_account_migration_rejects_malformed_trade_history():
    from trading_commander.paper_trading import migrate_paper_account

    with pytest.raises(ValueError, match="trade history is malformed"):
        migrate_paper_account({"initial_balance": 100, "balance": 100, "trades": ["not-a-trade"]})


def test_paper_account_migration_rejects_missing_balance_instead_of_resetting():
    from trading_commander.paper_trading import migrate_paper_account

    with pytest.raises(ValueError, match="balance is missing"):
        migrate_paper_account({"initial_balance": 1000, "trades": []})


def test_paper_account_migration_rejects_unknown_trade_status():
    from trading_commander.paper_trading import migrate_paper_account

    with pytest.raises(ValueError, match="trade status is invalid"):
        migrate_paper_account({
            "initial_balance": 1000, "balance": 900,
            "trades": [{"id": "x", "status": "PENDING"}],
        })


def test_paper_account_migration_preserves_zero_balance_without_reset():
    from trading_commander.paper_trading import migrate_paper_account

    migrated = migrate_paper_account({
        "initial_balance": 1000, "balance": 0,
        "equity_peak": 1000, "day_start_balance": 0,
        "trades": [], "paused": True,
    })
    assert migrated["balance"] == 0
    assert migrated["day_start_balance"] == 0
    assert migrated["paused"] is True


def test_delayed_scan_settles_at_exact_expiry_candle_not_latest_price():
    account = new_paper_account(1000)
    entry = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1,
        "observed_at": entry.isoformat(), "payout_rate": 0.8,
    }])
    expiry = entry + timedelta(minutes=1)
    later = entry + timedelta(minutes=3)
    quote = {
        "price": 1.5,
        "observed_at": later.isoformat(),
        "candles": [
            {"observed_at": expiry.isoformat(), "close": 1.11},
            {"observed_at": (entry + timedelta(minutes=2)).isoformat(), "close": 1.2},
            {"observed_at": later.isoformat(), "close": 1.5},
        ],
    }
    assert settle_due_trades(account, {"po.EURUSD_otc": quote}) == 1
    trade = account["trades"][0]
    assert trade["exit_time"] == expiry.isoformat()
    assert trade["exit_price"] == pytest.approx(1.11)
    assert trade["outcome"] == "WIN"


def test_paper_trade_remains_open_when_exact_expiry_candle_is_missing():
    account = new_paper_account(1000)
    entry = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1,
        "observed_at": entry.isoformat(), "payout_rate": 0.8,
    }])
    later = entry + timedelta(minutes=2)
    quote = {
        "price": 1.5,
        "observed_at": later.isoformat(),
        "candles": [{"observed_at": later.isoformat(), "close": 1.5}],
    }
    assert settle_due_trades(account, {"po.EURUSD_otc": quote}) == 0
    assert account["trades"][0]["status"] == "OPEN"


def test_legacy_settlement_quote_more_than_one_minute_late_is_not_used():
    account = new_paper_account(1000)
    entry = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc", "decision": "CALL", "price": 1.1,
        "observed_at": entry.isoformat(), "payout_rate": 0.8,
    }])
    later = entry + timedelta(minutes=2)
    assert settle_due_trades(account, {"po.EURUSD_otc": {
        "price": 1.5, "observed_at": later.isoformat()
    }}) == 0
    assert account["trades"][0]["status"] == "OPEN"


def test_schema_v2_trade_timestamps_migrate_to_completed_candle_close_once():
    from trading_commander.paper_trading import migrate_paper_account

    legacy = {
        "schema_version": 2,
        "initial_balance": 1000.0,
        "balance": 1000.0,
        "equity_peak": 1000.0,
        "day_start_balance": 1000.0,
        "trades": [{
            "id": "legacy-open",
            "symbol": "po.EURUSD_otc",
            "decision": "CALL",
            "entry_price": 1.1,
            "entry_time": "2026-12-28T10:00:00+00:00",
            "stake": 10.0,
            "risk_percent": 1.0,
            "payout_rate": 0.92,
            "status": "OPEN",
            "outcome": "PENDING",
            "pnl": 0.0,
        }],
        "paused": False,
    }
    migrated = migrate_paper_account(legacy)
    assert migrated["schema_version"] == 3
    assert migrated["trades"][0]["entry_time"] == "2026-12-28T10:01:00+00:00"
    assert migrate_paper_account(migrated) == migrated
    assert legacy["trades"][0]["entry_time"] == "2026-12-28T10:00:00+00:00"


def test_schema_v3_timestamps_are_not_shifted_again():
    from trading_commander.paper_trading import migrate_paper_account

    account = new_paper_account()
    account["trades"] = [{
        "id": "current",
        "symbol": "po.EURUSD_otc",
        "decision": "PUT",
        "entry_price": 1.1,
        "entry_time": "2026-12-28T10:01:00+00:00",
        "stake": 10.0,
        "risk_percent": 1.0,
        "payout_rate": 0.92,
        "status": "OPEN",
        "outcome": "PENDING",
        "pnl": 0.0,
    }]
    migrated = migrate_paper_account(account)
    assert migrated["trades"][0]["entry_time"] == "2026-12-28T10:01:00+00:00"
