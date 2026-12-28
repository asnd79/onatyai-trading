from trading_commander.paper_trading import (
    new_paper_account,
    normalize_payout_rate,
    open_paper_trades,
)


def test_normalize_provider_payout_fraction_and_percent():
    assert normalize_payout_rate(0.82) == 0.82
    assert normalize_payout_rate(82) == 0.82
    assert normalize_payout_rate({"value": 75}) == 0.75


def test_missing_or_invalid_provider_payout_is_rejected():
    assert normalize_payout_rate(None) is None
    assert normalize_payout_rate(0) is None
    assert normalize_payout_rate(101) is None
    assert normalize_payout_rate("not-a-number") is None


def test_paper_trade_uses_instrument_specific_payout():
    account = new_paper_account()
    opened = open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc",
        "decision": "CALL",
        "observed_at": "2026-12-28T12:00:00+00:00",
        "price": 1.05,
        "payout_rate": 82,
    }])
    assert opened == 1
    assert account["trades"][0]["payout_rate"] == 0.82


def test_paper_trade_does_not_assume_eighty_percent_without_quote():
    account = new_paper_account()
    opened = open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc",
        "decision": "PUT",
        "observed_at": "2026-12-28T12:00:00+00:00",
        "price": 1.05,
    }])
    assert opened == 0
    assert account["trades"] == []

 
def test_normalize_payout_supports_provider_object_shapes_and_inactive_quotes():
    assert normalize_payout_rate({"payout": 92}) == 0.92
    assert normalize_payout_rate({"percentage": 92}) == 0.92
    assert normalize_payout_rate({"value": 92, "active": False}) is None


def test_92_percent_payout_is_stored_on_virtual_trade():
    account = new_paper_account()
    opened = open_paper_trades(account, [{
        "symbol": "po.EURUSD_otc", "decision": "CALL",
        "observed_at": "2026-12-28T12:00:00+00:00", "price": 1.05,
        "payout_rate": {"value": 92, "active": True},
    }])
    assert opened == 1
    assert account["trades"][0]["payout_rate"] == 0.92
