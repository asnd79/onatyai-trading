from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import isfinite
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from trading_commander.free_market_data import FreeFeedError
from trading_commander.schemas import MarketSnapshot

BASE_URL = "https://otcfeed.com"
MAX_COMPLETED_CANDLE_AGE_SECONDS = 90


def _get_json(path: str, api_key: str = "", params: dict | None = None) -> dict:
    query = f"?{urlencode(params)}" if params else ""
    headers = {"Accept": "application/json", "User-Agent": "AI-Trading-Commander/1.0"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    request = Request(f"{BASE_URL}{path}{query}", headers=headers)
    try:
        with urlopen(request, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        provider_code = None
        try:
            error_payload = json.loads(body)
            detail = error_payload.get("error", body) if isinstance(error_payload, dict) else body
            provider_code = error_payload.get("code") if isinstance(error_payload, dict) else None
        except Exception:
            detail = body
        if exc.code == 401:
            message = "OTCFeed rejected the API key (HTTP 401). Check OTCFEED_API_KEY."
        elif exc.code == 403:
            message = "OTCFeed denied this request (HTTP 403). Check the plan and symbol access; no quota failover is allowed."
        elif exc.code == 429 and provider_code == "daily_quota_exceeded":
            message = "OTCFeed daily request quota exhausted (daily_quota_exceeded, HTTP 429). Wait for the UTC daily reset."
        elif exc.code == 429 and provider_code == "rate_limited":
            message = "OTCFeed per-minute rate limit reached (rate_limited, HTTP 429). Respect Retry-After; do not switch API keys."
        elif exc.code == 429:
            message = f"OTCFeed returned an unclassified HTTP 429 (provider code: {provider_code or 'unknown'}); quota failover is not permitted."
        else:
            message = f"OTCFeed request failed (HTTP {exc.code})."
        raise FreeFeedError(f"{message} Provider detail: {detail}") from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise FreeFeedError(f"OTCFeed connection/response error: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("ok") is False:
        detail = payload.get("error", "unexpected response") if isinstance(payload, dict) else "unexpected response"
        raise FreeFeedError(f"OTCFeed returned an invalid response: {detail}")
    return payload


def get_pocket_option_catalogue() -> list[dict]:
    """Public catalogue; does not consume the authenticated candle allowance."""
    payload = _get_json("/v1/symbols")
    rows = payload.get("symbols")
    if not isinstance(rows, list):
        raise FreeFeedError("OTCFeed did not return an instrument catalogue.")
    catalogue = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "")
        broker = str(row.get("broker") or "").lower()
        status = str(row.get("status") or "").lower()
        # OTCFeed's documented catalogue uses the canonical status "LIVE"
        # (uppercase). Normalize it and accept only current/open market states.
        if broker not in {"pocketoption", "pocket_option", "pocket option"}:
            continue
        if not symbol.startswith("po.") or not symbol.lower().endswith("_otc"):
            continue
        if status and status not in {"live", "open", "active", "trading"}:
            continue
        payout = row.get("payout")
        if isinstance(payout, dict) and payout.get("active") is False:
            continue
        # OTCFeed documents the quote timestamp inside payout.at (Unix seconds).
        # Preserve provider provenance; never substitute the local retrieval time.
        payout_observed_at = row.get("payout_observed_at") if payout is not None else None
        if isinstance(payout, dict) and payout.get("at") is not None:
            raw_at = payout.get("at")
            try:
                if isinstance(raw_at, bool):
                    raise ValueError("boolean payout timestamp")
                payout_observed_at = datetime.fromtimestamp(float(raw_at), timezone.utc).isoformat()
            except (TypeError, ValueError, OverflowError, OSError):
                # Keep an explicit provider top-level timestamp if present; otherwise unknown.
                pass
        catalogue.append({
            "symbol": symbol,
            "name": str(row.get("name") or symbol),
            "payout": payout,
            "payout_observed_at": payout_observed_at,
            "status": status or "unknown",
        })
    if not catalogue:
        raise FreeFeedError("No open Pocket Option OTC instruments were returned by OTCFeed.")
    return catalogue


def _wilder_rsi(closes: list[float], period: int = 14) -> float:
    """Calculate classic Wilder RSI from closes using RMA-smoothed gains/losses."""
    if period < 1 or len(closes) <= period:
        raise ValueError("Wilder RSI requires at least period + 1 closing prices.")
    changes = [float(closes[i]) - float(closes[i - 1]) for i in range(1, len(closes))]
    gains = [max(change, 0.0) for change in changes[:period]]
    losses = [max(-change, 0.0) for change in changes[:period]]
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    for change in changes[period:]:
        gain = max(change, 0.0)
        loss = max(-change, 0.0)
        avg_gain = ((period - 1) * avg_gain + gain) / period
        avg_loss = ((period - 1) * avg_loss + loss) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    if avg_gain == 0:
        return 0.0
    return 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)


def build_otcfeed_snapshot(api_key: str, symbol: str, timeframe: str = "1m"):
    if not api_key or not api_key.strip():
        raise FreeFeedError("OTCFeed API key is missing. Add OTCFEED_API_KEY in Streamlit Secrets.")
    if not symbol.startswith("po.") or not symbol.lower().endswith("_otc"):
        raise FreeFeedError("Only Pocket Option OTC symbols are accepted.")
    payload = _get_json(
        "/v1/candles",
        api_key,
        {"symbol": symbol, "tf": timeframe, "limit": 200},
    )
    rows = payload.get("candles")
    if not isinstance(rows, list):
        raise FreeFeedError("OTCFeed returned an invalid candle list.")
    complete_rows = [row for row in rows if isinstance(row, dict) and row.get("complete") is True]
    if len(complete_rows) < 30:
        raise FreeFeedError("OTCFeed returned fewer than 30 completed candles; signal blocked.")
    bars = []
    for row in complete_rows:
        try:
            raw_stamp = row["time"]
            if isinstance(raw_stamp, bool):
                raise FreeFeedError("OTCFeed returned a boolean candle timestamp; signal blocked.")
            stamp = int(raw_stamp)
            if isinstance(raw_stamp, float) and raw_stamp != stamp:
                raise FreeFeedError("OTCFeed returned a fractional candle timestamp; signal blocked.")
            if any(isinstance(row[key], bool) for key in ("open", "high", "low", "close")):
                raise FreeFeedError("OTCFeed returned boolean OHLC values; signal blocked.")
            bar = {
                "time": datetime.fromtimestamp(stamp, timezone.utc),
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
            }
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise FreeFeedError("OTCFeed returned a malformed candle.") from exc
        values = [bar[k] for k in ("open", "high", "low", "close")]
        if not all(isfinite(value) and value > 0 for value in values):
            raise FreeFeedError("OTCFeed returned invalid candle prices.")
        if bar["high"] < max(bar["open"], bar["close"], bar["low"]) or bar["low"] > min(bar["open"], bar["close"], bar["high"]):
            raise FreeFeedError("OTCFeed returned inconsistent OHLC values.")
        bars.append(bar)
    bars.sort(key=lambda item: item["time"])
    # Diagnose duplicate timestamps separately from real gaps. Never synthesize candles.
    timestamps = [bar["time"] for bar in bars]
    duplicate_times = sorted({stamp for stamp in timestamps if timestamps.count(stamp) > 1})
    if duplicate_times:
        examples = ", ".join(stamp.isoformat() for stamp in duplicate_times[:3])
        raise FreeFeedError(
            f"OTCFeed data quality: {symbol}; duplicate completed candle timestamps "
            f"({len(duplicate_times)} distinct duplicate minute(s)); examples UTC: {examples}. "
            "Signal blocked; no candles were fabricated."
        )
    unaligned = [stamp for stamp in timestamps if stamp.second != 0 or stamp.microsecond != 0]
    if unaligned:
        examples = ", ".join(stamp.isoformat() for stamp in unaligned[:3])
        raise FreeFeedError(
            f"OTCFeed timestamp alignment issue: {symbol}; {len(unaligned)} completed candle(s) "
            f"are not aligned to the minute boundary; examples UTC: {examples}. Signal blocked."
        )
    gaps = []
    for previous, current in zip(bars, bars[1:]):
        delta = int((current["time"] - previous["time"]).total_seconds())
        if delta != 60:
            missing_count = max(0, delta // 60 - 1) if delta > 60 else 0
            gaps.append((previous["time"], current["time"], delta, missing_count))
    discarded_pre_gap_bars = 0
    if gaps:
        # A gap in older history does not invalidate a sufficiently long, fresh,
        # contiguous suffix. Restart all rolling indicators after the latest gap;
        # never bridge the gap or synthesize missing candles.
        last_gap_current = gaps[-1][1]
        cut_index = next(i for i, bar in enumerate(bars) if bar["time"] == last_gap_current)
        discarded_pre_gap_bars = cut_index
        bars = bars[cut_index:]
        if len(bars) < 30:
            missing_total = sum(item[3] for item in gaps)
            examples = "; ".join(
                f"after {prev.isoformat()} before {cur.isoformat()} ({count} missing minute(s), gap {delta}s)"
                for prev, cur, delta, count in gaps[:3]
            )
            raise FreeFeedError(
                f"OTCFeed candle continuity failure: {symbol}; latest continuous segment has "
                f"{len(bars)} completed candles (minimum 30); received {len(timestamps)}; "
                f"{len(gaps)} discontinuity/discontinuities; {missing_total} missing minute(s). "
                f"Examples UTC: {examples}. Signal blocked; no candles were fabricated."
            )
    now = datetime.now(timezone.utc)
    last = bars[-1]
    last_close_time = last["time"] + timedelta(seconds=60)
    age = (now - last_close_time).total_seconds()
    if age < -5 or age > MAX_COMPLETED_CANDLE_AGE_SECONDS:
        raise FreeFeedError(f"OTCFeed latest completed candle is stale ({age:.0f}s); signal blocked.")

    closes = [bar["close"] for bar in bars]
    highs = [bar["high"] for bar in bars]
    lows = [bar["low"] for bar in bars]
    diffs = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    rsi = _wilder_rsi(closes)
    features = {
        "provider": "OTCFeed Pocket Option OTC",
        "provider_symbol": symbol,
        "venue": "pocketoption_otc",
        "timeframe_seconds": 60,
        "is_otc": True,
        "observed_at_utc": last_close_time.isoformat(),
        "completed_candle_closes": [
            {"observed_at": (bar["time"] + timedelta(seconds=60)).isoformat(), "close": bar["close"]}
            for bar in bars
        ],
        "feed_age_seconds": age,
        "completed_bars": len(bars),
        "missing_intervals": 0,
        "discarded_pre_gap_bars": discarded_pre_gap_bars,
        "data_validated": True,
        "price": closes[-1],
        "sma_5": sum(closes[-5:]) / 5,
        "sma_20": sum(closes[-20:]) / 20,
        "rsi_14": rsi,
        "change_1m_pct": (closes[-1] / closes[-2] - 1) * 100,
        "change_5m_pct": (closes[-1] / closes[-6] - 1) * 100,
        "range_14_pct": (max(highs[-14:]) - min(lows[-14:])) / closes[-1] * 100,
        "payout": (payload.get("payout") or {}).get("value") if isinstance(payload.get("payout"), dict) else None,
    }
    snapshot = MarketSnapshot(
        snapshot_id=f"otcfeed-{symbol}-{int(last_close_time.timestamp())}",
        symbol=symbol,
        asset_class="other",
        price=closes[-1],
        source="OTCFeed Pocket Option OTC (third-party read-only feed)",
        observed_at=last_close_time,
        verified=True,
        is_otc=True,
    )
    return snapshot, features


def test_otcfeed_api_key(api_key: str, symbol: str) -> dict:
    """Perform one read-only diagnostic request; never used for quota rotation or trading."""
    if not api_key or not api_key.strip():
        raise FreeFeedError("Secondary OTCFeed API key is missing.")
    if not symbol.startswith("po.") or not symbol.lower().endswith("_otc"):
        raise FreeFeedError("Only Pocket Option OTC symbols are accepted for the key test.")
    payload = _get_json(
        "/v1/candles",
        api_key,
        {"symbol": symbol, "tf": "1m", "limit": 30},
    )
    rows = payload.get("candles")
    if not isinstance(rows, list) or not rows:
        raise FreeFeedError("The secondary key was accepted, but no candle data was returned.")
    completed = [row for row in rows if isinstance(row, dict) and row.get("complete") is True]
    if not completed:
        raise FreeFeedError("The key was accepted, but no completed candles were returned.")
    bars = []
    for row in completed:
        try:
            stamp = int(row["time"])
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise FreeFeedError(
                "The secondary key was accepted, but OTCFeed returned a completed candle with an invalid timestamp."
            ) from exc
        try:
            datetime.fromtimestamp(stamp, timezone.utc)
        except (OverflowError, OSError, ValueError) as exc:
            raise FreeFeedError(
                "The secondary key was accepted, but OTCFeed returned an out-of-range candle timestamp."
            ) from exc
        try:
            values = {key: float(row[key]) for key in ("open", "high", "low", "close")}
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise FreeFeedError(
                "The secondary key was accepted, but OTCFeed returned malformed OHLC data."
            ) from exc
        if not all(isfinite(value) and value > 0 for value in values.values()):
            raise FreeFeedError(
                "The secondary key was accepted, but OTCFeed returned non-finite or non-positive OHLC values."
            )
        if values["high"] < max(values["open"], values["close"], values["low"]) or values["low"] > min(values["open"], values["close"], values["high"]):
            raise FreeFeedError(
                "The secondary key was accepted, but OTCFeed returned inconsistent OHLC values."
            )
        bars.append((stamp, values))
    timestamps = [item[0] for item in bars]
    latest = max(timestamps)
    try:
        latest_completed_utc = datetime.fromtimestamp(latest, timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError) as exc:
        raise FreeFeedError(
            "The secondary key was accepted, but OTCFeed returned an out-of-range candle timestamp."
        ) from exc
    duplicate_count = len(timestamps) - len(set(timestamps))
    unaligned_count = sum(1 for stamp in timestamps if stamp % 60 != 0)
    ordered = sorted(set(timestamps))
    gaps = [
        (previous, current, max(0, (current - previous) // 60 - 1))
        for previous, current in zip(ordered, ordered[1:])
        if current - previous != 60
    ]
    missing_minutes = sum(item[2] for item in gaps)
    return {
        "authenticated": True,
        "symbol": symbol,
        "candles_returned": len(rows),
        "completed_candles": len(completed),
        "latest_completed_utc": latest_completed_utc,
        "duplicate_timestamps": duplicate_count,
        "unaligned_timestamps": unaligned_count,
        "discontinuities": len(gaps),
        "missing_minutes": missing_minutes,
        "continuity_valid": duplicate_count == 0 and unaligned_count == 0 and not gaps,
        "ohlc_valid": True,
    }
