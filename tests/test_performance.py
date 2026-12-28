import pytest

from trading_commander.performance import performance_summary, wilson_interval


def trade(outcome, pnl, symbol="po.EURUSD_otc", stake=10, payout=0.8):
    return {"status": "CLOSED", "outcome": outcome, "pnl": pnl,
            "stake": stake, "payout_rate": payout, "symbol": symbol}


def test_wilson_interval_is_none_without_decisions():
    assert wilson_interval(0, 0) is None


def test_wilson_interval_contains_observed_rate_and_is_wide_for_small_sample():
    low, high = wilson_interval(7, 3)
    assert low < 70 < high
    assert high - low > 40


def test_summary_excludes_open_and_pending_and_ties_from_win_rate():
    rows = [
        trade("WIN", 8), trade("LOSS", -10), trade("TIE", 0),
        {"status": "OPEN", "outcome": "PENDING", "pnl": 0, "stake": 10},
    ]
    result = performance_summary(rows)
    assert result["closed"] == 3
    assert result["decided"] == 2
    assert result["win_rate"] == pytest.approx(50)
    assert result["ties"] == 1


def test_profit_roi_expectancy_and_break_even():
    result = performance_summary([trade("WIN", 8), trade("LOSS", -10)])
    assert result["net_pnl"] == pytest.approx(-2)
    assert result["total_stake"] == pytest.approx(20)
    assert result["roi_pct"] == pytest.approx(-10)
    assert result["profit_factor"] == pytest.approx(0.8)
    assert result["expectancy_per_trade"] == pytest.approx(-1)
    assert result["break_even_win_rate"] == pytest.approx(55.5555555)


def test_per_symbol_is_separated_and_small_sample_warned():
    result = performance_summary([
        trade("WIN", 8, "po.EURUSD_otc"),
        trade("LOSS", -10, "po.GBPUSD_otc"),
    ])
    assert set(result["by_symbol"]) == {"po.EURUSD_otc", "po.GBPUSD_otc"}
    assert "Very small sample" in result["reliability"]


def test_invalid_negative_counts_rejected():
    with pytest.raises(ValueError):
        wilson_interval(-1, 2)
