from trading_commander.paper_session import reset_virtual_account_state


def test_reset_virtual_account_preserves_daily_provider_request_budget():
    state = {
        "paper_auto_enabled": True,
        "paper_account": {"balance": 12.0},
        "paper_api_calls": 14,
        "paper_api_day": "2026-12-28",
        "paper_last_error": "previous error",
    }
    replacement_account = {"balance": 1000.0}

    reset_virtual_account_state(state, replacement_account)

    assert state["paper_auto_enabled"] is False
    assert state["paper_account"] is replacement_account
    assert state["paper_last_error"] == ""
    assert state["paper_api_calls"] == 14
    assert state["paper_api_day"] == "2026-12-28"
