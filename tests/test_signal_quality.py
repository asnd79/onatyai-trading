from trading_commander.signal_quality import analyze_signal_quality


def trade(day, outcome, *, symbol="po.EURUSD_otc", decision="CALL",
          regime="directional_trend", alignment="aligned", confidence=80,
          rsi=60, m5=0.04, m1=0.02, gap=0.01, range_pct=0.5):
    pnl = 9.2 if outcome == "WIN" else -10
    return {
        "status": "CLOSED", "outcome": outcome, "pnl": pnl, "stake": 10,
        "symbol": symbol, "decision": decision,
        "entry_time": f"2026-12-{day:02d}T10:00:00+00:00",
        "exit_time": f"2026-12-{day:02d}T10:01:00+00:00",
        "signal_confidence_index": confidence,
        "signal_context": {"market_regime": regime, "timeframe_alignment": alignment,
                           "volatility_state": "contained"},
        "signal_features_at_entry": {"rsi_14": rsi, "change_5m_pct": m5,
                                     "change_1m_pct": m1, "sma_gap_pct": gap,
                                     "range_14_pct": range_pct},
    }


def test_quality_analysis_excludes_open_tie_and_unscored_rows():
    rows = [trade(i + 1, "WIN" if i % 2 == 0 else "LOSS") for i in range(6)]
    rows += [
        {"status": "OPEN", "outcome": "PENDING", "pnl": 0, "stake": 10},
        {"status": "CLOSED", "outcome": "TIE", "pnl": 0, "stake": 10},
    ]
    result = analyze_signal_quality(rows)
    assert result["closed_decisions"] == 6
    assert len(result["chronological_validation"]["windows"]) == 3


def test_market_regime_and_timeframe_segments_are_reported():
    rows = [trade(i + 1, "WIN" if i < 4 else "LOSS") for i in range(6)]
    result = analyze_signal_quality(rows)
    pairs = {(r["dimension"], r["segment"]) for r in result["segments"]}
    assert ("market_regime", "directional_trend") in pairs
    assert ("timeframe_alignment", "aligned") in pairs


def test_feature_contribution_is_direction_adjusted_and_not_causal():
    rows = [trade(1, "WIN", m5=0.08), trade(2, "LOSS", m5=-0.02),
            trade(3, "WIN", decision="PUT", m5=-0.06),
            trade(4, "LOSS", decision="PUT", m5=0.03)]
    result = analyze_signal_quality(rows)
    momentum = next(x for x in result["indicator_contributions"] if x["feature"].startswith("5m"))
    assert momentum["mean_wins"] > momentum["mean_losses"]
    assert momentum["interpretation"] == "exploratory_association_only"


def test_chronological_validation_refuses_naive_timestamps():
    row = trade(1, "WIN")
    row["entry_time"] = "2026-12-01T10:00:00"
    row["exit_time"] = "2026-12-01T10:01:00"
    result = analyze_signal_quality([row, trade(2, "LOSS"), trade(3, "WIN")])
    assert result["chronological_validation"]["available"] is False
