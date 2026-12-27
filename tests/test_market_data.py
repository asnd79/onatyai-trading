import json

import pytest

from trading_commander.market_data import MarketDataError, fetch_twelve_data_bars


def test_market_data_requires_key():
    with pytest.raises(MarketDataError, match="API key"):
        fetch_twelve_data_bars("EUR/USD", "")


def test_bad_response_raises(monkeypatch):
    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self): return json.dumps({"status": "error", "message": "invalid symbol"}).encode()

    monkeypatch.setattr("trading_commander.market_data.urlopen", lambda *a, **k: FakeResponse())
    with pytest.raises(MarketDataError, match="invalid symbol"):
        fetch_twelve_data_bars("INVALID", "key")


def test_valid_bars_are_sorted_ascending(monkeypatch):
    rows = []
    for minute in range(24, 0, -1):
        rows.append({"datetime": f"2026-12-27 10:{minute:02d}:00",
                     "open": "1.0", "high": "1.1", "low": "0.9", "close": "1.05"})
    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self): return json.dumps({"values": rows}).encode()
    monkeypatch.setattr("trading_commander.market_data.urlopen", lambda *a, **k: FakeResponse())
    bars = fetch_twelve_data_bars("EUR/USD", "key")
    assert len(bars) == 24
    assert [bar["time"] for bar in bars] == sorted(bar["time"] for bar in bars)
