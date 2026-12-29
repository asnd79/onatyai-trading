from trading_commander.free_engine import _evaluate


class Snapshot:
    def model_dump(self, mode=None):
        return {"snapshot_id": "test"}


def features(**overrides):
    values = {
        "sma_5": 1.101, "sma_20": 1.100, "change_5m_pct": 0.03,
        "rsi_14": 46, "change_1m_pct": -0.04, "range_14_pct": 1.4,
    }
    values.update(overrides)
    return values


def test_relaxed_v2_accepts_wider_bullish_setup():
    result = _evaluate(Snapshot(), features(), "relaxed_test")
    assert result["decision"] == "CALL"


def test_relaxed_v2_accepts_wider_bearish_setup():
    result = _evaluate(Snapshot(), features(
        sma_5=1.099, sma_20=1.100, change_5m_pct=-0.03,
        rsi_14=54, change_1m_pct=0.04, range_14_pct=1.4,
    ), "relaxed_test")
    assert result["decision"] == "PUT"


def test_relaxed_v2_still_blocks_flat_direction():
    result = _evaluate(Snapshot(), features(sma_5=1.100, sma_20=1.100), "relaxed_test")
    assert result["decision"] == "NO TRADE"


def test_relaxed_v2_still_blocks_excessive_volatility():
    result = _evaluate(Snapshot(), features(range_14_pct=1.51), "relaxed_test")
    assert result["decision"] == "NO TRADE"


def test_standard_uses_flexible_weighted_scoring():
    result = _evaluate(Snapshot(), features(), "standard")
    assert result["decision"] == "CALL"
    assert result["diagnostics"]["rules_version"] == "weighted-majority-v2"
