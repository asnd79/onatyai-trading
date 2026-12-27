from __future__ import annotations

import os
from datetime import datetime, timezone

import streamlit as st

from trading_commander.automated_engine import run_automated_analysis

st.set_page_config(page_title="AI Trading Commander V1", page_icon="📈", layout="wide")
st.title("AI Trading Commander V1")
st.caption("Automated market analysis • AI consensus • Manual trade execution only")
st.warning(
    "Research and Demo testing only. The app never connects to your Pocket Option account "
    "or places orders. Signals are not validated predictions or guarantees."
)


def setting(name: str, default: str = "") -> str:
    try:
        value = st.secrets.get(name, default)
    except Exception:
        value = default
    return os.getenv(name, value)


with st.sidebar:
    st.header("Market settings")
    symbol = st.selectbox("Instrument", ["EUR/USD", "GBP/USD", "USD/JPY", "BTC/USD", "ETH/USD", "XAU/USD"])
    asset_class = "crypto" if symbol in ("BTC/USD", "ETH/USD") else ("commodities" if symbol == "XAU/USD" else "forex")
    st.caption("Completed 1-minute candles • OTC disabled")
    st.divider()
    st.header("Connection status")
    td_key = setting("TWELVE_DATA_API_KEY")
    oa_key = setting("OPENAI_API_KEY")
    an_key = setting("ANTHROPIC_API_KEY")
    oa_model = setting("OPENAI_MODEL", "gpt-6.3-astra")
    an_model = setting("ANTHROPIC_MODEL", "claude-opus-5-6")
    st.write("Market data:", "Key configured" if td_key else "API key required")
    st.write("ChatGPT API:", "Key configured" if oa_key else "API key required")
    st.write("Claude API:", "Key configured" if an_key else "API key required")
    st.caption("API usage may incur separate charges. Store keys in Streamlit Secrets, never in source code.")

keys_ready = all([td_key, oa_key, an_key])
if not keys_ready:
    st.info(
        "To enable automatic mode, add TWELVE_DATA_API_KEY, OPENAI_API_KEY, and "
        "ANTHROPIC_API_KEY in Streamlit app Settings → Secrets. API billing is separate "
        "from ChatGPT/Claude web subscriptions."
    )

col1, col2, col3 = st.columns(3)
with col1:
    st.metric("Analysis horizon", "1 minute")
with col2:
    st.metric("Decision rule", "2-model agreement")
with col3:
    st.metric("Order execution", "Manual only")

if "signal_history" not in st.session_state:
    st.session_state.signal_history = []
if "last_analysis_bucket" not in st.session_state:
    st.session_state.last_analysis_bucket = None


def perform_analysis():
    now_bucket = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")
    if st.session_state.last_analysis_bucket == now_bucket:
        return None
    result = run_automated_analysis(
        symbol=symbol,
        asset_class=asset_class,
        twelve_data_key=td_key,
        openai_key=oa_key,
        openai_model=oa_model,
        anthropic_key=an_key,
        anthropic_model=an_model,
    )
    st.session_state.last_analysis_bucket = now_bucket
    st.session_state.signal_history.insert(0, {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "symbol": symbol,
        "decision": result["consensus"]["decision"],
        "snapshot_id": result["snapshot"]["snapshot_id"],
        "result": result,
    })
    st.session_state.signal_history = st.session_state.signal_history[:100]
    return result


def show_latest():
    if not st.session_state.signal_history:
        return
    latest_item = st.session_state.signal_history[0]
    result = latest_item["result"]
    st.subheader("Latest consensus")
    st.title(result["consensus"]["decision"])
    st.write(result["consensus"]["reason"])
    st.caption(
        f"{latest_item['symbol']} • completed candle: {result['snapshot']['observed_at']} "
        f"• feed age: {result['features']['feed_age_seconds']:.0f}s"
    )
    left, right = st.columns(2)
    with left:
        st.markdown("**ChatGPT assessment**")
        st.json(result["chatgpt"])
    with right:
        st.markdown("**Claude assessment**")
        st.json(result["claude"])
    with st.expander("Technical data used"):
        st.json(result["features"])


st.subheader("Automatic analysis")
auto_enabled = st.toggle(
    "Enable automatic scanning (one analysis per minute)",
    value=False,
    disabled=not keys_ready,
)
run_now = st.button("Run analysis now", type="primary", disabled=not keys_ready)

if run_now:
    try:
        with st.spinner("Fetching market data and requesting both AI assessments..."):
            perform_analysis()
    except Exception as exc:
        st.error(f"Analysis blocked: {exc}")

if auto_enabled:
    @st.fragment(run_every="60s")
    def automatic_panel():
        st.caption("Automatic scanner is active while this app remains open.")
        try:
            with st.spinner("Checking the latest completed candle..."):
                perform_analysis()
            show_latest()
        except Exception as exc:
            st.error(f"Automatic scan blocked: {exc}")
    automatic_panel()
else:
    st.caption("Automatic scanning is paused. Turn it on to scan once per minute.")

if not auto_enabled:
    show_latest()

if st.session_state.signal_history:
    st.subheader("Recent signal log")
    st.dataframe(
        [{"UTC time": item["checked_at"], "Instrument": item["symbol"],
          "Decision": item["decision"], "Snapshot": item["snapshot_id"]}
         for item in st.session_state.signal_history],
        use_container_width=True,
        hide_index=True,
    )

st.divider()
st.caption(
    "Twelve Data candles may differ from Pocket Option quotes. OTC is unsupported. "
    "This prototype has no measured win rate. CALL/PUT agreement is not proof of an edge. "
    "Use Demo only and verify instrument and payout manually."
)
