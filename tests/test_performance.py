import pytest
from trading_commander.performance import performance_summary, wilson_interval


def trade(outcome, pnl, symbol="po.EURUSD_otc", stake=10, payout=.8, exit_time=None):
    row = {"status":"CLOSED","outcome":outcome,"pnl":pnl,"stake":stake,
           "payout_rate":payout,"symbol":symbol}
    if exit_time:
        row["exit_time"] = exit_time
    return row


def test_wilson_interval_none_and_small_sample_width():
    assert wilson_interval(0, 0) is None
    low, high = wilson_interval(7, 3)
    assert low < 70 < high and high - low > 40


def test_only_closed_win_loss_decisions_count_for_rate():
    rows = [trade("WIN", 8), trade("LOSS", -10), trade("TIE", 0),
            {"status":"OPEN","outcome":"PENDING","pnl":0,"stake":10}]
    result = performance_summary(rows)
    assert result["closed"] == 3 and result["decided"] == 2
    assert result["win_rate"] == pytest.approx(50)
    assert result["ties"] == 1


def test_roi_profit_factor_expectancy_and_break_even():
    result = performance_summary([trade("WIN", 8), trade("LOSS", -10)])
    assert result["net_pnl"] == pytest.approx(-2)
    assert result["roi_pct"] == pytest.approx(-10)
    assert result["profit_factor"] == pytest.approx(.8)
    assert result["expectancy_per_trade"] == pytest.approx(-1)
    assert result["break_even_win_rate"] == pytest.approx(55.5555555)


def test_pair_breakdown_and_small_sample_warning():
    result = performance_summary([trade("WIN", 8), trade("LOSS", -10, "po.GBPUSD_otc")])
    assert set(result["by_symbol"]) == {"po.EURUSD_otc", "po.GBPUSD_otc"}
    assert "صغيرة" in result["reliability"]


def test_max_consecutive_losses_uses_chronological_exit_time():
    # Account history is newest-first; the statistics must count oldest-to-newest.
    rows = [
        trade("WIN", 8, exit_time="2026-12-29T12:03:00+00:00"),
        trade("LOSS", -10, exit_time="2026-12-29T12:02:00+00:00"),
        trade("LOSS", -10, exit_time="2026-12-29T12:01:00+00:00"),
        trade("WIN", 8, exit_time="2026-12-29T12:00:00+00:00"),
    ]
    assert performance_summary(rows)["max_consecutive_losses"] == 2


def test_max_consecutive_losses_without_timestamps_uses_account_order():
    rows = [trade("LOSS", -10), trade("LOSS", -10), trade("WIN", 8)]
    assert performance_summary(rows)["max_consecutive_losses"] == 2


def test_negative_counts_rejected():
    with pytest.raises(ValueError):
        wilson_interval(-1, 2)
