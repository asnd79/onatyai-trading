import pytest

from trading_commander.request_budget import (
    MIN_REQUESTS_PER_CYCLE,
    PAPER_DAILY_REQUEST_BUDGET,
    has_auto_request_reserve,
)


def test_auto_daily_budget_keeps_headroom_below_provider_free_allowance():
    assert PAPER_DAILY_REQUEST_BUDGET == 40
    assert MIN_REQUESTS_PER_CYCLE == 2
    assert has_auto_request_reserve(0)
    assert has_auto_request_reserve(38)
    assert not has_auto_request_reserve(39)
    assert not has_auto_request_reserve(40)


@pytest.mark.parametrize("invalid_value", [-1, None, "not-a-count"])
def test_auto_budget_fails_closed_for_invalid_request_counts(invalid_value):
    assert not has_auto_request_reserve(invalid_value)
