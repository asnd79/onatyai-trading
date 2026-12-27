from __future__ import annotations
from datetime import datetime, timezone
import streamlit as st
from trading_commander.free_engine import analyze_free_mode

st.set_page_config(page_title="AI Trading Commander V1",page_icon="📈",layout="wide")
st.title("AI Trading Commander V1")
st.caption("Free automatic technical scanner • manual trade execution only")
st.warning("Demo and research only. No Pocket Option connection or order execution. Signals are not validated predictions.")
with st.sidebar:
    st.header("Free mode")
    symbol=st.selectbox("Instrument",["EUR/USD","GBP/USD","USD/JPY","AUD/USD","BTC/USD","ETH/USD","XAU/USD"],index=4)
    st.caption("BTC/ETH: free 1-minute feeds with Binance → Coinbase → Kraken fallback. Forex/gold: Yahoo Finance 1-minute candles. OTC is disabled.")
    st.info("No paid AI or market-data keys are required. BTC/USD is the default because crypto trades through weekends.")
st.metric("Mode","FREE AUTO")
st.metric("Analysis","Technical rules • 1-minute candles")
st.metric("Execution","Manual only")
if "free_history" not in st.session_state: st.session_state.free_history=[]
if "last_free_bucket" not in st.session_state: st.session_state.last_free_bucket=None

def scan():
    bucket=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")
    if st.session_state.last_free_bucket==bucket: return
    result=analyze_free_mode(symbol)
    st.session_state.last_free_bucket=bucket
    st.session_state.free_history.insert(0,{"time":datetime.now(timezone.utc).isoformat(),"symbol":symbol,"result":result})
    st.session_state.free_history=st.session_state.free_history[:100]

st.subheader("Automatic analysis")
auto=st.toggle("Enable automatic scan (once per minute)",value=False)
run=st.button("Analyze now",type="primary")
if run:
    try:
        with st.spinner("Fetching free market data and calculating indicators..."): scan()
    except Exception as exc: st.error(f"Analysis blocked: {exc}")
if auto:
    @st.fragment(run_every="60s")
    def scanner():
        try:
            with st.spinner("Scanning latest completed candle..."): scan()
            if st.session_state.free_history:
                item=st.session_state.free_history[0]; result=item["result"]
                st.subheader("Latest signal")
                st.title(result["decision"])
                st.write(result["reason"])
                st.caption(f'{item["symbol"]} • {result["snapshot"]["observed_at"]} • Feed age: {result["features"]["feed_age_seconds"]:.0f}s')
                with st.expander("Indicators and source"): st.json(result["features"])
        except Exception as exc: st.error(f"No signal: {exc}")
    scanner()
else:
    st.caption("Scanner is paused. Enable it to request one scan per minute while this page remains active.")
if not auto and st.session_state.free_history:
    item=st.session_state.free_history[0]; result=item["result"]
    st.subheader("Latest signal")
    st.title(result["decision"])
    st.write(result["reason"])
    st.caption(f'{item["symbol"]} • {result["snapshot"]["observed_at"]} • Feed age: {result["features"]["feed_age_seconds"]:.0f}s')
    with st.expander("Indicators and source"): st.json(result["features"])
if st.session_state.free_history:
    st.subheader("Signal history")
    st.dataframe([{"UTC":x["time"],"Symbol":x["symbol"],"Decision":x["result"]["decision"],"Price":x["result"]["snapshot"]["price"]} for x in st.session_state.free_history],use_container_width=True,hide_index=True)
st.divider()
st.markdown("**Important limitations**")
st.write("Crypto market data uses public exchange endpoints (Binance, Coinbase Exchange, then Kraken fallback); access, availability, rate limits and data terms may vary. Binance may be region-restricted. Forex/gold use Yahoo Finance through yfinance, an unofficial method with no uptime, latency or data-license guarantee. Prices can differ from Pocket Option; OTC is unsupported. The engine uses fixed technical rules, not ChatGPT or Claude. No win rate or profitability has been established. Free hosting may sleep; automatic scanning only runs while the app is awake and open. Use Demo only.")
