from __future__ import annotations
from datetime import datetime, timezone
import streamlit as st

from trading_commander.free_engine import analyze_free_mode, analyze_otcharts_mode
from trading_commander.otcharts_feed import get_pocket_option_catalogue

st.set_page_config(page_title="AI Trading Commander V1", page_icon="📈", layout="wide")
st.title("AI Trading Commander V1")
st.caption("Automatic technical analysis • manual trade execution only")
st.warning("Demo and research only. No broker login, account access, or order execution. Signals are not validated predictions.")

@st.cache_data(ttl=3600, show_spinner=False)
def load_otc_catalogue(api_key: str):
    return get_pocket_option_catalogue(api_key)

with st.sidebar:
    st.header("Market data")
    source = st.selectbox(
        "Data source",
        ["Free public markets", "Pocket Option OTC (OTCharts)"],
        index=0,
    )
    if source == "Free public markets":
        symbol = st.selectbox("Instrument", ["EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD", "BTC/USD", "ETH/USD", "XAU/USD"], index=4)
        st.caption("BTC/ETH: Binance → Coinbase → Kraken. Forex/gold: Yahoo Finance. These are not Pocket Option OTC quotes.")
        st.info("No API key required for these public feeds.")
        otc_api_key = None
    else:
        otc_api_key = st.secrets.get("OTCHARTS_API_KEY", "")
        if not otc_api_key:
            st.error("OTCharts key not found. Add OTCHARTS_API_KEY in Streamlit → Settings → Secrets.")
            symbol = None
        else:
            try:
                with st.spinner("Loading Pocket Option OTC instrument list (one API request)..."):
                    catalogue = load_otc_catalogue(otc_api_key)
                labels = {f'{item["name"]} — {item["symbol"]}': item["symbol"] for item in catalogue}
                selected_label = st.selectbox("Pocket Option OTC instrument", list(labels.keys()))
                symbol = labels[selected_label]
                st.caption(f"{len(catalogue)} instruments returned by OTCharts. The free API key may expose only five.")
                st.caption("OTCharts is a third-party read-only data provider, not Pocket Option's official API.")
            except Exception as exc:
                st.error(f"Could not load OTCharts instruments: {exc}")
                symbol = None

st.subheader("Operating mode")
st.metric("Analysis", "1-minute candles")
st.metric("Execution", "Manual only")
if source == "Pocket Option OTC (OTCharts)":
    st.info("Free OTCharts keys do not include live streaming. Each manual analysis requests one candle window. Automatic minute-by-minute polling is disabled to protect your 200-request trial allowance.")
else:
    st.caption("Free public feeds are scanned only while this page is open and the app is awake.")

if "free_history" not in st.session_state:
    st.session_state.free_history = []
if "last_free_bucket" not in st.session_state:
    st.session_state.last_free_bucket = None

def scan():
    if source == "Pocket Option OTC (OTCharts)":
        result = analyze_otcharts_mode(otc_api_key, symbol, 60)
    else:
        bucket = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")
        if st.session_state.last_free_bucket == bucket:
            return
        result = analyze_free_mode(symbol)
        st.session_state.last_free_bucket = bucket
    st.session_state.free_history.insert(0, {
        "time": datetime.now(timezone.utc).isoformat(),
        "symbol": symbol,
        "source": source,
        "result": result,
    })
    st.session_state.free_history = st.session_state.free_history[:100]

st.subheader("Market scan")
if source == "Pocket Option OTC (OTCharts)":
    if st.button("Analyze selected OTC instrument", type="primary", disabled=not bool(symbol)):
        try:
            with st.spinner("Requesting Pocket Option OTC candles and checking data quality..."):
                scan()
        except Exception as exc:
            st.error(f"Analysis blocked: {exc}")
else:
    auto = st.toggle("Enable automatic scan (once per minute)", value=False)
    run = st.button("Analyze now", type="primary")
    if run:
        try:
            with st.spinner("Fetching free market data and calculating indicators..."):
                scan()
        except Exception as exc:
            st.error(f"Analysis blocked: {exc}")
    if auto:
        @st.fragment(run_every="60s")
        def scanner():
            try:
                with st.spinner("Scanning latest completed candle..."):
                    scan()
                if st.session_state.free_history:
                    item = st.session_state.free_history[0]
                    result = item["result"]
                    st.subheader("Latest signal")
                    st.title(result["decision"])
                    st.write(result["reason"])
                    st.caption(f'{item["symbol"]} • {result["snapshot"]["observed_at"]} • Feed age: {result["features"]["feed_age_seconds"]:.0f}s')
                    with st.expander("Indicators and source"):
                        st.json(result["features"])
            except Exception as exc:
                st.error(f"No signal: {exc}")
        scanner()
    else:
        st.caption("Scanner is paused. Enable it to request one scan per minute while this page remains active.")

if st.session_state.free_history:
    item = st.session_state.free_history[0]
    result = item["result"]
    st.subheader("Latest signal")
    st.title(result["decision"])
    st.write(result["reason"])
    st.caption(f'{item["symbol"]} • {result["snapshot"]["observed_at"]} • {result["snapshot"]["source"]} • Feed age: {result["features"]["feed_age_seconds"]:.0f}s')
    with st.expander("Indicators and source"):
        st.json(result["features"])
    st.subheader("Signal history")
    st.dataframe([
        {"UTC": x["time"], "Symbol": x["symbol"], "Source": x["source"], "Decision": x["result"]["decision"], "Price": x["result"]["snapshot"]["price"]}
        for x in st.session_state.free_history
    ], use_container_width=True, hide_index=True)

st.divider()
st.markdown("**Important limitations**")
st.write("OTCharts is a third-party, read-only data service. The OTC feed is distinct from real forex and exchange prices; its candles use the Pocket Option venue clock and are normalized to UTC. The free API tier is limited to 200 requests in its first month, five instruments and no live streaming, according to the provider's current documentation. This app therefore fetches OTC candles only on manual request and blocks signals when history is short, stale, malformed or contains gaps. It does not connect to your Pocket Option account and cannot execute trades. The signal rules are experimental; no win rate or profitability has been established. Use Demo only.")
