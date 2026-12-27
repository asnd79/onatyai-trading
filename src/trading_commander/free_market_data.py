from __future__ import annotations
from datetime import datetime, timezone
from math import isfinite
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from trading_commander.schemas import MarketSnapshot

YAHOO_SYMBOLS = {"EUR/USD":"EURUSD=X","GBP/USD":"GBPUSD=X","USD/JPY":"JPY=X","AUD/USD":"AUDUSD=X","BTC/USD":"BTC-USD","ETH/USD":"ETH-USD","XAU/USD":"GC=F"}
BINANCE_SYMBOLS = {"BTC/USD":"BTCUSDT", "ETH/USD":"ETHUSDT"}
FOREX_SYMBOLS = {"EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD"}

class FreeFeedError(RuntimeError):
    pass

def stale_feed_message(symbol: str, age: float, now: datetime) -> str:
    """Explain the common weekend FX closure without weakening stale-data protection."""
    utc_now = now.astimezone(timezone.utc)
    weekday = utc_now.weekday()
    weekend_closed = (
        (weekday == 4 and utc_now.hour >= 22)
        or weekday == 5
        or (weekday == 6 and utc_now.hour < 22)
    )
    if symbol in FOREX_SYMBOLS and weekend_closed:
        return (
            f"{symbol} market is normally closed for the weekend; the latest candle is "
            f"{age:.0f}s old. No signal will be issued. Recheck after the market reopens "
            "(approximately Sunday 22:00 UTC; broker hours may differ)."
        )
    return f"Free market data is stale ({age:.0f}s); signal blocked. No signal will be issued."

def _validated_snapshot(symbol: str, bars: list[dict], provider: str, provider_symbol: str, now: datetime):
    if len(bars) < 30:
        raise FreeFeedError("At least 30 completed one-minute candles are required.")
    bars.sort(key=lambda b: b["time"])
    last = bars[-1]
    observed = last["time"]
    age = (now - observed).total_seconds()
    if age < 0 or age > 180:
        raise FreeFeedError(stale_feed_message(symbol, age, now))
    closes=[b["close"] for b in bars]; highs=[b["high"] for b in bars]; lows=[b["low"] for b in bars]
    sma5=sum(closes[-5:])/5; sma20=sum(closes[-20:])/20
    diffs=[closes[i]-closes[i-1] for i in range(1,len(closes))]
    gains=[max(x,0) for x in diffs[-14:]]; losses=[abs(min(x,0)) for x in diffs[-14:]]
    ag=sum(gains)/14; al=sum(losses)/14
    rsi=100.0 if al==0 and ag>0 else (50.0 if al==0 else 100-100/(1+ag/al))
    features={"provider":provider,"provider_symbol":provider_symbol,"observed_at_utc":observed.isoformat(),"feed_age_seconds":age,"completed_bars":len(bars),"price":closes[-1],"sma_5":sma5,"sma_20":sma20,"rsi_14":rsi,"change_1m_pct":(closes[-1]/closes[-2]-1)*100,"change_5m_pct":(closes[-1]/closes[-6]-1)*100,"range_14_pct":(max(highs[-14:])-min(lows[-14:]))/closes[-1]*100}
    if provider_symbol in BINANCE_SYMBOLS.values():
        features["quote_basis"] = "USDT-quoted; USDT is used as a USD proxy and may have a small basis difference."
    asset_class="crypto" if symbol in ("BTC/USD","ETH/USD") else ("commodities" if symbol=="XAU/USD" else "forex")
    snap=MarketSnapshot(snapshot_id=f"{provider_symbol}-{int(observed.timestamp())}",symbol=symbol,asset_class=asset_class,price=closes[-1],source=provider,observed_at=observed,verified=True,is_otc=False)
    return snap,features

def _request_json(url: str, provider: str):
    request = Request(url, headers={"User-Agent": "AI-Trading-Commander/1.0", "Accept": "application/json"})
    try:
        with urlopen(request, timeout=8) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise FreeFeedError(f"{provider} free crypto feed unavailable: {exc}") from exc

def _binance_bars(symbol: str, now: datetime) -> tuple[list[dict], str]:
    pair = BINANCE_SYMBOLS[symbol]
    query = urlencode({"symbol": pair, "interval": "1m", "limit": 100})
    payload = _request_json(f"https://api.binance.com/api/v3/klines?{query}", "Binance")
    if not isinstance(payload, list):
        raise FreeFeedError("Binance returned an unexpected candle response.")
    now_ms = int(now.timestamp() * 1000)
    bars=[]
    for candle in payload:
        try:
            close_ms=int(candle[6])
            if close_ms >= now_ms: continue
            bar={"time":datetime.fromtimestamp(close_ms/1000,timezone.utc),"open":float(candle[1]),"high":float(candle[2]),"low":float(candle[3]),"close":float(candle[4])}
        except (IndexError, TypeError, ValueError, OverflowError) as exc:
            raise FreeFeedError("Binance returned a malformed candle.") from exc
        if not all(isfinite(bar[k]) and bar[k] > 0 for k in ("open","high","low","close")):
            raise FreeFeedError("Binance returned invalid candle prices.")
        bars.append(bar)
    return bars, pair

def _coinbase_bars(symbol: str, now: datetime) -> tuple[list[dict], str]:
    pair = symbol.replace("/", "-")
    query = urlencode({"granularity": 60})
    payload = _request_json(f"https://api.exchange.coinbase.com/products/{pair}/candles?{query}", "Coinbase Exchange")
    if not isinstance(payload, list):
        raise FreeFeedError("Coinbase returned an unexpected candle response.")
    bars=[]
    current_minute=int(now.timestamp()//60)*60
    for candle in payload:
        try:
            start=int(candle[0])
            if start >= current_minute: continue
            bar={"time":datetime.fromtimestamp(start+60,timezone.utc),"low":float(candle[1]),"high":float(candle[2]),"open":float(candle[3]),"close":float(candle[4])}
        except (IndexError, TypeError, ValueError, OverflowError) as exc:
            raise FreeFeedError("Coinbase returned a malformed candle.") from exc
        if not all(isfinite(bar[k]) and bar[k] > 0 for k in ("open","high","low","close")):
            raise FreeFeedError("Coinbase returned invalid candle prices.")
        bars.append(bar)
    return bars, pair

def _kraken_bars(symbol: str, now: datetime) -> tuple[list[dict], str]:
    pair = {"BTC/USD":"XBTUSD", "ETH/USD":"ETHUSD"}[symbol]
    query = urlencode({"pair": pair, "interval": 1})
    payload = _request_json(f"https://api.kraken.com/0/public/OHLC?{query}", "Kraken")
    if not isinstance(payload, dict) or payload.get("error"):
        raise FreeFeedError(f"Kraken returned an error: {payload.get('error') if isinstance(payload, dict) else 'invalid response'}")
    result=payload.get("result", {})
    rows=next((v for k,v in result.items() if k != "last" and isinstance(v,list)), None)
    if not rows or len(rows)<2:
        raise FreeFeedError("Kraken returned too few candles.")
    bars=[]
    # Kraken's final row is the still-forming candle; never use it.
    for candle in rows[:-1]:
        try:
            start=int(candle[0])
            bar={"time":datetime.fromtimestamp(start+60,timezone.utc),"open":float(candle[1]),"high":float(candle[2]),"low":float(candle[3]),"close":float(candle[4])}
        except (IndexError, TypeError, ValueError, OverflowError) as exc:
            raise FreeFeedError("Kraken returned a malformed candle.") from exc
        if not all(isfinite(bar[k]) and bar[k] > 0 for k in ("open","high","low","close")):
            raise FreeFeedError("Kraken returned invalid candle prices.")
        bars.append(bar)
    return bars, pair

def _crypto_bars(symbol: str, now: datetime):
    failures=[]
    for provider, fetcher in (("Binance", _binance_bars), ("Coinbase", _coinbase_bars), ("Kraken", _kraken_bars)):
        try:
            bars, pair=fetcher(symbol, now)
            # A provider that returns stale/incomplete history must not block trying the next one.
            if len(bars)<30:
                raise FreeFeedError(f"{provider} returned fewer than 30 completed candles.")
            latest=max(b["time"] for b in bars)
            age=(now-latest).total_seconds()
            if age<0 or age>180:
                raise FreeFeedError(f"{provider} candles are stale ({age:.0f}s).")
            return bars, pair, provider
        except Exception as exc:
            failures.append(f"{provider}: {exc}")
    raise FreeFeedError("All free crypto feeds failed. " + " | ".join(failures))

def build_free_snapshot(symbol: str):
    if symbol not in YAHOO_SYMBOLS:
        raise FreeFeedError(f"{symbol} is not supported by the free feed.")
    now = datetime.now(timezone.utc)
    if symbol in BINANCE_SYMBOLS:
        bars, provider_symbol, provider = _crypto_bars(symbol, now)
        quote = "USDT quote" if provider == "Binance" else "USD quote"
        return _validated_snapshot(
            symbol, bars, f"{provider} public market-data API (no key; {quote})", provider_symbol, now
        )
    try:
        import yfinance as yf
        frame = yf.Ticker(YAHOO_SYMBOLS[symbol]).history(period="1d", interval="1m", auto_adjust=False, prepost=False)
    except Exception as exc:
        raise FreeFeedError(f"Yahoo Finance free market-data request failed: {exc}") from exc
    if frame is None or frame.empty:
        raise FreeFeedError("Yahoo Finance returned no 1-minute candles.")
    bars=[]
    for idx,row in frame.iterrows():
        stamp=idx.to_pydatetime()
        if stamp.tzinfo is None:
            raise FreeFeedError("Yahoo provider timestamp has no timezone.")
        stamp=stamp.astimezone(timezone.utc)
        if stamp >= now.replace(second=0,microsecond=0):
            continue
        bar={"time":stamp,"open":float(row["Open"]),"high":float(row["High"]),"low":float(row["Low"]),"close":float(row["Close"])}
        if not all(isfinite(bar[k]) and bar[k]>0 for k in ("open","high","low","close")):
            raise FreeFeedError("Yahoo Finance returned invalid candle prices.")
        bars.append(bar)
    return _validated_snapshot(
        symbol, bars, "Yahoo Finance via yfinance (unofficial free access)", YAHOO_SYMBOLS[symbol], now
    )
