from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from trading_commander.free_market_data import FreeFeedError
from trading_commander.schemas import MarketSnapshot

BASE_URL = "https://otcharts.com"
POCKET_OPTION_VENUE = "otc"


def _get_json(path: str, api_key: str, params: dict | None = None) -> dict:
    if not api_key or not api_key.strip():
        raise FreeFeedError("OTCharts API key is missing. Add OTCHARTS_API_KEY in Streamlit Secrets.")
    query = f"?{urlencode(params)}" if params else ""
    request = Request(
        f"{BASE_URL}{path}{query}",
        headers={
            "Authorization": f"Bearer {api_key.strip()}",
            "Accept": "application/json",
            "User-Agent": "AI-Trading-Commander/1.0",
        },
    )
    try:
        with urlopen(request, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        # Preserve OTCharts' JSON refusal body so users can distinguish plan,
        # key, quota and venue problems without exposing the API credential.
        status = getattr(exc, "code", None)
        body = ""
        if status is not None and hasattr(exc, "read"):
            try:
                body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                body = ""
        try:
            detail = json.loads(body).get("error", body) if body else ""
        except Exception:
            detail = body
        if status == 402:
            raise FreeFeedError(
                "OTCharts returned HTTP 402: the API key is recognized, but the provider is not currently allowing this account's API plan. "
                "OTCharts currently states that its free API tier is paused. This is a provider-side plan restriction, not a Streamlit Secrets problem. "
                "Do not keep retrying; contact OTCharts support or use a paid API plan only if you choose. "
                f"Provider detail: {detail}"
            ) from exc
        if status == 403:
            raise FreeFeedError(
                f"OTCharts returned HTTP 403: the selected plan does not open this venue or instrument. Check GET /v1/venues and the five free instruments. Provider detail: {detail}"
            ) from exc
        if status == 401:
            raise FreeFeedError(
                "OTCharts returned HTTP 401: the key is missing, revoked, unknown, or the account email is unconfirmed. Check the key in Streamlit Secrets and the OTCharts account. "
                f"Provider detail: {detail}"
            ) from exc
        raise FreeFeedError(
            f"OTCharts request failed (HTTP {status if status is not None else 'network'}): {detail or str(exc)}"
        ) from exc
    if not isinstance(payload, dict):
        raise FreeFeedError("OTCharts returned an unexpected response.")
    if payload.get("error"):
        raise FreeFeedError(f"OTCharts refused the request: {payload['error']}")
    return payload


def get_pocket_option_catalogue(api_key: str) -> list[dict]:
    """Fetch the current Pocket Option OTC symbols; this consumes one API request."""
    payload = _get_json("/v1/symbols", api_key, {"venue": POCKET_OPTION_VENUE})
    rows = payload.get("symbols")
    if not isinstance(rows, list):
        raise FreeFeedError("OTCharts did not return a Pocket Option symbol catalogue.")
    catalogue = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("symbol"):
            continue
        catalogue.append({
            "symbol": str(row["symbol"]),
            "name": str(row.get("name") or row["symbol"]),
            "payout": row.get("payout"),
            "is_otc": bool(row.get("isOtc", True)),
            "open": row.get("open"),
        })
    # Pocket Option can keep closed instruments in its catalogue while continuing
    # to publish candles. Never present those as currently tradable.
    catalogue = [item for item in catalogue if item["open"] is not False]
    if not catalogue:
        raise FreeFeedError("No currently open Pocket Option OTC instruments were returned.")
    return catalogue


def build_otcharts_snapshot(api_key: str, symbol: str, timeframe: int = 60):
    """Fetch one historical candle window from OTCharts. Never poll this endpoint on a timer."""
    payload = _get_json(
        "/v1/candles",
        api_key,
        {"venue": POCKET_OPTION_VENUE, "symbol": symbol, "tf": timeframe, "limit": 100},
    )
    rows = payload.get("candles")
    if not isinstance(rows, list):
        raise FreeFeedError("OTCharts returned an invalid candle list.")
    if len(rows) < 30:
        raise FreeFeedError("OTCharts returned fewer than 30 candles; signal blocked.")

    gaps = payload.get("gaps") or {}
    missing_bars = int(gaps.get("missingBars", 0) or 0)
    gap_runs = int(gaps.get("runs", 0) or 0)
    if missing_bars or gap_runs:
        raise FreeFeedError(
            f"OTCharts candle history contains gaps ({gap_runs} gap runs, {missing_bars} missing bars); signal blocked."
        )

    now = datetime.now(timezone.utc)
    bars = []
    for row in rows:
        try:
            stamp = int(row["time"])
            # Pocket Option OTC candles use a UTC+2 venue clock; normalize it to UTC.
            if POCKET_OPTION_VENUE == "otc":
                stamp -= 2 * 60 * 60
            candle_open = datetime.fromtimestamp(stamp, timezone.utc)
            candle_close = candle_open.timestamp() + timeframe
            if candle_close > now.timestamp():
                continue  # Never calculate a signal from a still-forming candle.
            observed = datetime.fromtimestamp(candle_close, timezone.utc)
            bar = {
                "time": observed,
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
            }
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise FreeFeedError("OTCharts returned a malformed candle.") from exc
        if not all(isfinite(bar[k]) and bar[k] > 0 for k in ("open", "high", "low", "close")):
            raise FreeFeedError("OTCharts returned invalid candle prices.")
        bars.append(bar)

    bars.sort(key=lambda item: item["time"])
    last = bars[-1]
    age = (now - last["time"]).total_seconds()
    if age < -timeframe or age > max(180, timeframe * 3):
        raise FreeFeedError(f"OTCharts latest candle is stale or has an invalid timestamp ({age:.0f}s); signal blocked.")

    closes = [item["close"] for item in bars]
    highs = [item["high"] for item in bars]
    lows = [item["low"] for item in bars]
    diffs = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(value, 0) for value in diffs[-14:]]
    losses = [abs(min(value, 0)) for value in diffs[-14:]]
    avg_gain = sum(gains) / 14
    avg_loss = sum(losses) / 14
    rsi = 100.0 if avg_loss == 0 and avg_gain > 0 else (50.0 if avg_loss == 0 else 100 - 100 / (1 + avg_gain / avg_loss))
    features = {
        "provider": "OTCharts Pocket Option OTC",
        "provider_symbol": symbol,
        "venue": POCKET_OPTION_VENUE,
        "timeframe_seconds": timeframe,
        "is_otc": True,
        "observed_at_utc": last["time"].isoformat(),
        "feed_age_seconds": age,
        "completed_bars": len(bars),
        "missing_bars": missing_bars,
        "price": closes[-1],
        "sma_5": sum(closes[-5:]) / 5,
        "sma_20": sum(closes[-20:]) / 20,
        "rsi_14": rsi,
        "change_1m_pct": (closes[-1] / closes[-2] - 1) * 100,
        "change_5m_pct": (closes[-1] / closes[-6] - 1) * 100,
        "range_14_pct": (max(highs[-14:]) - min(lows[-14:])) / closes[-1] * 100,
    }
    snapshot = MarketSnapshot(
        snapshot_id=f"otcharts-{symbol}-{int(last['time'].timestamp())}",
        symbol=symbol,
        asset_class="forex" if any(token in symbol.upper() for token in ("USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF")) else "other",
        price=closes[-1],
        source="OTCharts Pocket Option OTC (third-party read-only feed)",
        observed_at=last["time"],
        verified=True,
        is_otc=True,
    )
    return snapshot, features
