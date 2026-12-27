from __future__ import annotations
from datetime import datetime, timezone
from math import isfinite
from trading_commander.schemas import MarketSnapshot

YAHOO_SYMBOLS = {"EUR/USD":"EURUSD=X","GBP/USD":"GBPUSD=X","USD/JPY":"JPY=X","AUD/USD":"AUDUSD=X","BTC/USD":"BTC-USD","ETH/USD":"ETH-USD","XAU/USD":"GC=F"}
FOREX_SYMBOLS = {"EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD"}

class FreeFeedError(RuntimeError):
    pass

def stale_feed_message(symbol: str, age: float, now: datetime) -> str:
    """Explain the common weekend FX closure without weakening stale-data protection."""
    utc_now = now.astimezone(timezone.utc)
    weekday = utc_now.weekday()  # Monday=0, Sunday=6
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

def build_free_snapshot(symbol: str):
    if symbol not in YAHOO_SYMBOLS:
        raise FreeFeedError(f"{symbol} is not supported by the free feed.")
    try:
        import yfinance as yf
        frame = yf.Ticker(YAHOO_SYMBOLS[symbol]).history(period="1d", interval="1m", auto_adjust=False, prepost=False)
    except Exception as exc:
        raise FreeFeedError(f"Free market-data request failed: {exc}") from exc
    if frame is None or frame.empty:
        raise FreeFeedError("Free provider returned no 1-minute candles.")
    now = datetime.now(timezone.utc)
    bars=[]
    for idx,row in frame.iterrows():
        stamp=idx.to_pydatetime()
        if stamp.tzinfo is None:
            raise FreeFeedError("Provider timestamp has no timezone.")
        bar={"time":stamp.astimezone(timezone.utc).isoformat(),"open":float(row["Open"]),"high":float(row["High"]),"low":float(row["Low"]),"close":float(row["Close"])}
        if not all(isfinite(bar[k]) and bar[k]>0 for k in ("open","high","low","close")):
            raise FreeFeedError("Provider returned invalid candle prices.")
        bars.append(bar)
    bars.sort(key=lambda x:x["time"])
    minute=now.replace(second=0,microsecond=0)
    completed=[b for b in bars if datetime.fromisoformat(b["time"])<minute]
    if len(completed)<30:
        raise FreeFeedError("At least 30 completed one-minute candles are required.")
    last=completed[-1]; observed=datetime.fromisoformat(last["time"]); age=(now-observed).total_seconds()
    if age<0 or age>180:
        raise FreeFeedError(stale_feed_message(symbol, age, now))
    closes=[b["close"] for b in completed]; highs=[b["high"] for b in completed]; lows=[b["low"] for b in completed]
    sma5=sum(closes[-5:])/5; sma20=sum(closes[-20:])/20
    diffs=[closes[i]-closes[i-1] for i in range(1,len(closes))]
    gains=[max(x,0) for x in diffs[-14:]]; losses=[abs(min(x,0)) for x in diffs[-14:]]
    ag=sum(gains)/14; al=sum(losses)/14
    rsi=100.0 if al==0 and ag>0 else (50.0 if al==0 else 100-100/(1+ag/al))
    features={"provider":"Yahoo Finance via yfinance (unofficial free access)","provider_symbol":YAHOO_SYMBOLS[symbol],"observed_at_utc":observed.isoformat(),"feed_age_seconds":age,"completed_bars":len(completed),"price":closes[-1],"sma_5":sma5,"sma_20":sma20,"rsi_14":rsi,"change_1m_pct":(closes[-1]/closes[-2]-1)*100,"change_5m_pct":(closes[-1]/closes[-6]-1)*100,"range_14_pct":(max(highs[-14:])-min(lows[-14:]))/closes[-1]*100}
    snap=MarketSnapshot(snapshot_id=f"{YAHOO_SYMBOLS[symbol]}-{int(observed.timestamp())}",symbol=symbol,asset_class="crypto" if symbol in ("BTC/USD","ETH/USD") else ("commodities" if symbol=="XAU/USD" else "forex"),price=closes[-1],source=features["provider"],observed_at=observed,verified=True,is_otc=False)
    return snap,features
