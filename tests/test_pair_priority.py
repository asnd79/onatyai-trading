import pytest
from trading_commander.pair_priority import rank_selected_pairs

def trade(symbol, outcome, pnl, stake=10, payout=.92):
    return {"symbol": symbol, "status": "CLOSED", "outcome": outcome, "pnl": pnl, "stake": stake, "payout_rate": payout}

def sample(symbol, wins, losses, payout=.92):
    return [trade(symbol, "WIN", 10*payout, payout=payout) for _ in range(wins)] + [trade(symbol, "LOSS", -10, payout=payout) for _ in range(losses)]

def test_no_history_preserves_user_order_and_explores_all_pairs():
    result = rank_selected_pairs(["po.A_otc", "po.B_otc"], [])
    assert result["ordered_symbols"] == ["po.A_otc", "po.B_otc"]
    assert result["ranked_count"] == 0 and result["exploration_count"] == 2

def test_small_samples_do_not_get_misleading_priority():
    result = rank_selected_pairs(["po.A_otc", "po.B_otc"], sample("po.A_otc", 3, 1) + sample("po.B_otc", 1, 3))
    assert result["ordered_symbols"] == ["po.A_otc", "po.B_otc"] and result["ranked_count"] == 0

def test_evidence_ready_pair_is_ranked_by_conservative_edge():
    result = rank_selected_pairs(["po.B_otc", "po.A_otc"], sample("po.A_otc", 8, 0) + sample("po.B_otc", 4, 4))
    assert result["ordered_symbols"][0] == "po.A_otc"
    assert result["rows"][0]["status"] == "RANKED" and result["rows"][0]["closed_decisions"] == 8

def test_ties_open_trades_and_other_pairs_do_not_inflate_sample():
    trades = sample("po.A_otc", 7, 0) + [{"symbol":"po.A_otc","status":"CLOSED","outcome":"TIE","pnl":0,"stake":10,"payout_rate":.92}, {"symbol":"po.A_otc","status":"OPEN","outcome":"PENDING","pnl":0,"stake":10,"payout_rate":.92}, trade("po.UNRELATED_otc","WIN",9.2)]
    result = rank_selected_pairs(["po.A_otc"], trades)
    assert result["rows"][0]["closed_decisions"] == 7 and result["rows"][0]["status"] == "EXPLORATION"

def test_insufficient_payout_coverage_keeps_pair_in_exploration():
    trades = [trade("po.A_otc","WIN",9.2,payout=.92) for _ in range(4)] + [trade("po.A_otc","LOSS",-10,payout=None) for _ in range(4)]
    result = rank_selected_pairs(["po.A_otc"], trades)
    assert result["rows"][0]["payout_coverage_pct"] == pytest.approx(50)
    assert result["rows"][0]["status"] == "EXPLORATION"

def test_unproven_pairs_remain_in_user_order_after_ranked_pairs():
    trades = sample("po.A_otc", 8, 0) + sample("po.B_otc", 5, 3)
    result = rank_selected_pairs(["po.C_otc","po.B_otc","po.A_otc"], trades)
    assert result["ordered_symbols"] == ["po.A_otc","po.B_otc","po.C_otc"]
    assert result["rows"][2]["status"] == "EXPLORATION"