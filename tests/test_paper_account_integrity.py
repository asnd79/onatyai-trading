from copy import deepcopy

import pytest

from trading_commander.paper_trading import migrate_paper_account


def base_account(trade):
    return {
        "schema_version": 2,
        "initial_balance": 1000.0,
        "balance": 1000.0,
        "equity_peak": 1000.0,
        "day_start_balance": 1000.0,
        "trades": [trade],
        "paused": False,
    }


def open_trade(**overrides):
    trade = {
        "id": "trade-1",
        "symbol": "po.EURUSD_otc",
        "decision": "CALL",
        "entry_price": 1.1,
        "entry_time": "2026-12-28T10:00:00+00:00",
        "stake": 10.0,
        "risk_percent": 1.0,
        "payout_rate": 0.92,
        "status": "OPEN",
        "outcome": "PENDING",
        "exit_price": None,
        "exit_time": "",
        "pnl": 0.0,
    }
    trade.update(overrides)
    return trade


@pytest.mark.parametrize("bad", [True, float("nan"), float("inf"), float("-inf"), 0, -1, "bad"])
def test_migration_rejects_invalid_entry_prices(bad):
    with pytest.raises(ValueError, match="entry_price"):
        migrate_paper_account(base_account(open_trade(entry_price=bad)))


@pytest.mark.parametrize("bad", [True, float("nan"), float("inf"), 0, -1, "bad"])
def test_migration_rejects_invalid_stakes(bad):
    with pytest.raises(ValueError, match="stake"):
        migrate_paper_account(base_account(open_trade(stake=bad)))


@pytest.mark.parametrize("bad", [True, float("nan"), float("inf"), 0, -1, 1.01, "bad"])
def test_migration_rejects_invalid_risk_percentages(bad):
    with pytest.raises(ValueError, match="risk_percent"):
        migrate_paper_account(base_account(open_trade(risk_percent=bad)))


@pytest.mark.parametrize("bad", [True, float("nan"), float("inf"), 0, -1, 101, "bad"])
def test_migration_rejects_invalid_payout_rates(bad):
    with pytest.raises(ValueError, match="payout_rate"):
        migrate_paper_account(base_account(open_trade(payout_rate=bad)))


@pytest.mark.parametrize("bad", [True, float("nan"), float("inf"), 0, -1, "bad"])
def test_migration_rejects_invalid_exit_prices(bad):
    trade = open_trade(exit_price=bad)
    with pytest.raises(ValueError, match="exit_price"):
        migrate_paper_account(base_account(trade))


@pytest.mark.parametrize("bad", [True, float("nan"), float("inf"), "-inf", "bad"])
def test_migration_rejects_non_finite_realized_pnl(bad):
    trade = open_trade(pnl=bad)
    with pytest.raises(ValueError, match="pnl"):
        migrate_paper_account(base_account(trade))


@pytest.mark.parametrize("field", ["entry_time", "exit_time"])
def test_migration_rejects_naive_or_malformed_trade_timestamps(field):
    trade = open_trade(**{field: "2026-12-28T10:00:00"})
    with pytest.raises(ValueError, match=field):
        migrate_paper_account(base_account(trade))


def test_migration_rejects_invalid_trade_direction():
    with pytest.raises(ValueError, match="direction"):
        migrate_paper_account(base_account(open_trade(decision="HOLD")))


def test_migration_rejects_duplicate_trade_identifiers():
    account = base_account(open_trade())
    account["trades"].append(open_trade())
    with pytest.raises(ValueError, match="duplicated"):
        migrate_paper_account(account)


@pytest.mark.parametrize("outcome", ["PENDING", "UNKNOWN", None])
def test_migration_rejects_invalid_closed_trade_outcomes(outcome):
    trade = open_trade(
        status="CLOSED",
        outcome=outcome,
        exit_price=1.2,
        exit_time="2026-12-28T10:01:00+00:00",
    )
    with pytest.raises(ValueError, match="outcome"):
        migrate_paper_account(base_account(trade))


def test_migration_normalizes_legacy_percentage_payout_without_losing_history():
    trade = open_trade(payout_rate=92)
    account = base_account(trade)
    migrated = migrate_paper_account(account)
    assert migrated["trades"][0]["payout_rate"] == pytest.approx(0.92)
    assert account["trades"][0]["payout_rate"] == 92
