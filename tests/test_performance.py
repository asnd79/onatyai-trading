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


def test_realized_win_loss_economics_and_payout_coverage():
    rows = [
        trade("WIN", 9.2, stake=10, payout=.92),
        trade("WIN", 4.6, stake=5, payout=.92),
        trade("LOSS", -20, stake=20, payout=None),
    ]
    result = performance_summary(rows)
    assert result["average_win_pnl"] == pytest.approx(6.9)
    assert result["average_loss_pnl"] == pytest.approx(-20)
    assert result["average_win_return_pct"] == pytest.approx(92)
    assert result["average_loss_return_pct"] == pytest.approx(-100)
    assert result["payout_coverage_pct"] == pytest.approx(200 / 3)
    assert result["weighted_average_payout"] == pytest.approx(.92)
    assert result["break_even_win_rate"] == pytest.approx(100 / 1.92)
    assert result["gross_profit"] == pytest.approx(13.8)
    assert result["gross_loss"] == pytest.approx(20)


def test_weighted_payout_uses_stake_weights_not_simple_average():
    rows = [
        trade("WIN", 9.2, stake=10, payout=.92),
        trade("LOSS", -10, stake=10, payout=.8),
    ]
    result = performance_summary(rows)
    assert result["average_payout"] == pytest.approx(.86)
    assert result["weighted_average_payout"] == pytest.approx(.86)


def test_pair_breakdown_and_small_sample_warning():
    result = performance_summary([trade("WIN", 8), trade("LOSS", -10, "po.GBPUSD_otc")])
    assert set(result["by_symbol"]) == {"po.EURUSD_otc", "po.GBPUSD_otc"}
    assert result["by_symbol"]["po.EURUSD_otc"]["average_win_pnl"] == pytest.approx(8)
    assert result["by_symbol"]["po.GBPUSD_otc"]["average_loss_pnl"] == pytest.approx(-10)
    assert "صغيرة" in result["reliability"]


def test_max_consecutive_losses_uses_chronological_exit_time():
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


def test_stake_asymmetry_exposes_larger_losing_positions():
    rows = [trade("WIN", 3.68, stake=4, payout=.92), trade("LOSS", -10, stake=10, payout=.92)]
    rows[0]["risk_percent"] = .4
    rows[1]["risk_percent"] = 1.0
    result = performance_summary(rows)
    assert result["average_win_stake"] == pytest.approx(4)
    assert result["average_loss_stake"] == pytest.approx(10)
    assert result["loss_to_win_stake_ratio"] == pytest.approx(2.5)
    assert result["average_win_risk_percent"] == pytest.approx(.4)
    assert result["average_loss_risk_percent"] == pytest.approx(1.0)

def test_settlement_audit_detects_incorrect_recorded_pnl():
    rows = [trade("WIN", 9.2, stake=10, payout=.92), trade("LOSS", -8, stake=10, payout=.92), trade("TIE", 0, stake=10, payout=.92)]
    audit = performance_summary(rows)["settlement_audit"]
    assert audit["checked"] == 3
    assert audit["consistent"] == 2
    assert audit["mismatch_count"] == 1
    assert audit["mismatches"][0]["outcome"] == "LOSS"
    assert audit["mismatches"][0]["difference"] == pytest.approx(2)

def test_winning_trade_without_payout_is_unavailable_to_settlement_audit():
    result = performance_summary([trade("WIN", 5, stake=10, payout=None)])
    assert result["settlement_audit"]["checked"] == 0
    assert result["settlement_audit"]["unavailable"] == 1

def test_per_symbol_includes_stake_asymmetry():
    rows = [trade("WIN", 3.68, stake=4, payout=.92), trade("LOSS", -10, stake=10, payout=.92)]
    data = performance_summary(rows)["by_symbol"]["po.EURUSD_otc"]
    assert data["average_win_stake"] == pytest.approx(4)
    assert data["average_loss_stake"] == pytest.approx(10)
    assert data["loss_to_win_stake_ratio"] == pytest.approx(2.5)
