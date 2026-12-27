from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json

from trading_commander.schemas import MarketSnapshot


class MarketDataError(RuntimeError):
    pass


def fetch_twelve_data_bars(
    symbol: str, api_key: str, *, interval: str = "1min", outputsize: int = 60
) -> list[dict]:
    """Fetch OHLCV bars from Twelve Data. Timestamps are explicitly requested in UTC."""
    if not api_key:
        raise MarketDataError("Twelve Data API key is not configured.")
    params = {
        "symbol": symbol,
        "interval": interval,
        "outputsize": outputsize,
        "timezone": "UTC",
        "order": "desc",
        "apikey": api_key,
    }
    url = "https://api.twelvedata.com/time_series?" + urlencode(params)
    request = Request(url, headers={"User-Agent": "AI-Trading-Commander/1.0"})
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise MarketDataError(f"Market data request failed: {exc}") from exc

    if payload.get("status") == "error" or "values" not in payload:
        raise MarketDataError(payload.get("message", "Unexpected market data response."))

    bars = []
    for item in payload["values"]:
        try:
            stamp = datetime.strptime(item["datetime"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            bar = {
                "time": stamp.isoformat(),
                "open": float(item["open"]),
                "high": float(item["high"]),
                "low": float(item["low"]),
                "close": float(item["close"]),
                "volume": float(item.get("volume") or 0),
            }
        except (KeyError, TypeError, ValueError) as exc:
            raise MarketDataError(f"Malformed OHLC bar: {exc}") from exc
        if not all(isfinite(bar[k]) for k in ("open", "high", "low", "close")):
            raise MarketDataError("Market data contains a non-finite price.")
        if min(bar["open"], bar["high"], bar["low"], bar["close"]) <= 0:
            raise MarketDataError("Market data contains a non-positive price.")
        bars.append(bar)

    if len(bars) < 20:
        raise MarketDataError("At least 20 one-minute bars are required for analysis.")
    return sorted(bars, key=lambda row: row["time"])


def latest_completed_snapshot(symbol: str, asset_class: str, api_key: str) -> tuple[MarketSnapshot, list[dict], dict]:
    bars = fetch_twelve_data_bars(symbol, api_key)
    now = datetime.now(timezone.utc)
    # Exclude the currently forming minute candle.
    current_minute = now.replace(second=0, microsecond=0)
    completed = [bar for bar in bars if datetime.fromisoformat(bar["time"]) < current_minute]
    if len(completed) < 20:
        raise MarketDataError("Not enough completed candles returned by the provider.")

    latest = completed[-1]
    observed_at = datetime.fromisoformat(latest["time"])
    snapshot = MarketSnapshot(
        snapshot_id=f"{symbol.replace('/', '-')}-{int(observed_at.timestamp())}",
        symbol=symbol,
        asset_class=asset_class,
        price=latest["close"],
        source="Twelve Data REST API (1min)",
        observed_at=observed_at,
        verified=True,
        is_otc=False,
    )
    closes = [bar["close"] for bar in completed]
    sma_5 = sum(closes[-5:]) / 5
    sma_20 = sum(closes[-20:]) / 20
    changes = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(change, 0) for change in changes[-14:]]
    losses = [abs(min(change, 0)) for change in changes[-14:]]
    avg_gain = sum(gains) / 14
    avg_loss = sum(losses) / 14
    rsi = 100.0 if avg_loss == 0 and avg_gain > 0 else (50.0 if avg_loss == 0 else 100 - (100 / (1 + avg_gain / avg_loss)))
    features = {
        "last_completed_candle_utc": latest["time"],
        "bars_used": min(len(completed), 60),
        "sma_5": sma_5,
        "sma_20": sma_20,
        "rsi_14": rsi,
        "change_1_bar_pct": ((closes[-1] / closes[-2]) - 1) * 100,
        "change_5_bars_pct": ((closes[-1] / closes[-6]) - 1) * 100,
        "latest_candles": completed[-20:],
        "feed_age_seconds": (now - observed_at).total_seconds(),
    }
    return snapshot, completed, features
