import pytest

from trading_commander.signal_journal import new_signal, set_outcome, summarize


def test_only_directional_signals_can_be_journaled():
    with pytest.raises(ValueError, match="Only CALL or PUT"):
        new_signal("po.EURUSD_otc", "NO TRADE", 1.1, "not aligned")


def test_outcome_summary_excludes_pending_ties_and_unverified():
    signals = [
        {"outcome": "WIN"}, {"outcome": "LOSS"}, {"outcome": "WIN"},
        {"outcome": "TIE"}, {"outcome": "PENDING"}, {"outcome": "UNVERIFIED"},
    ]
    result = summarize(signals)
    assert result["total"] == 6
    assert result["decided"] == 3
    assert result["win_rate"] == pytest.approx(66.6666667)
    assert result["ties"] == 1
    assert result["pending"] == 1
    assert result["unverified"] == 1


def test_win_rate_is_unknown_without_decided_results():
    assert summarize([{"outcome": "PENDING"}])["win_rate"] is None


def test_set_outcome_validates_and_returns_copy():
    original = new_signal("po.EURUSD_otc", "CALL", 1.1, "test")
    updated = set_outcome(original, "win")
    assert updated["outcome"] == "WIN"
    assert original["outcome"] == "PENDING"
    with pytest.raises(ValueError, match="Outcome must be"):
        set_outcome(original, "maybe")
