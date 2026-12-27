from trading_commander.free_engine import analyze_free_mode

class FakeSnapshot:
    def model_dump(self, mode=None): return {"snapshot_id":"test"}

def test_no_trade_when_rules_not_aligned(monkeypatch):
    f={"sma_5":10,"sma_20":10,"change_5m_pct":0,"rsi_14":50,"change_1m_pct":0,"range_14_pct":0.2}
    monkeypatch.setattr("trading_commander.free_engine.build_free_snapshot",lambda symbol:(FakeSnapshot(),f))
    assert analyze_free_mode("EUR/USD")["decision"]=="NO TRADE"

def test_call_on_bullish_setup(monkeypatch):
    f={"sma_5":1.101,"sma_20":1.100,"change_5m_pct":0.04,"rsi_14":58,"change_1m_pct":0.01,"range_14_pct":0.2}
    monkeypatch.setattr("trading_commander.free_engine.build_free_snapshot",lambda symbol:(FakeSnapshot(),f))
    assert analyze_free_mode("EUR/USD")["decision"]=="CALL"

def test_volatility_blocks_signal(monkeypatch):
    f={"sma_5":1.101,"sma_20":1.100,"change_5m_pct":0.04,"rsi_14":58,"change_1m_pct":0.01,"range_14_pct":1.2}
    monkeypatch.setattr("trading_commander.free_engine.build_free_snapshot",lambda symbol:(FakeSnapshot(),f))
    assert analyze_free_mode("EUR/USD")["decision"]=="NO TRADE"
