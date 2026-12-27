from __future__ import annotations

from datetime import datetime, timezone
import streamlit as st

from trading_commander.ai_review import review_signal_with_models
from trading_commander.free_engine import analyze_otcharts_mode
from trading_commander.otcharts_feed import get_pocket_option_catalogue

st.set_page_config(page_title="AI Trading Commander • Pocket Option", page_icon="📈", layout="wide")
st.title("AI Trading Commander")
st.caption("Pocket Option OTC only • Gemini + Groq review • manual execution only")
st.warning(
    "Demo and research only. No Pocket Option login, account access, or order execution. "
    "Signals are experimental and have no verified win rate."
)

@st.cache_data(ttl=1800, show_spinner=False)
def load_otc_catalogue(api_key: str):
    return get_pocket_option_catalogue(api_key)

def secret(*names: str) -> str:
    for name in names:
        value = st.secrets.get(name, "")
        if value:
            return str(value).strip()
    return ""

with st.sidebar:
    st.header("Pocket Option OTC")
    otc_api_key = secret("OTCHARTS_API_KEY")
    gemini_key = secret("GEMINI_API_KEY", "GOOGLE_API_KEY")
    groq_key = secret("GROQ_API_KEY")
    gemini_model = secret("GEMINI_MODEL") or "gemini-2.5-flash"
    groq_model = secret("GROQ_MODEL") or "openai/gpt-oss-20b"

    st.caption("Data source: OTCharts Pocket Option OTC venue")
    st.caption("Analysis timeframe: 1-minute candles")
    st.caption("Execution: manual only")
    st.divider()
    st.subheader("AI reviewers")
    st.write(f"Gemini: {'Connected key found' if gemini_key else 'Not configured'}")
    st.write(f"Groq: {'Connected key found' if groq_key else 'Not configured'}")
    st.caption("AI reviews are optional commentary and cannot override the technical engine.")

symbol = None
catalogue = []
if not otc_api_key:
    st.error("OTCharts key not found. Add OTCHARTS_API_KEY in Streamlit → Settings → Secrets.")
else:
    try:
        with st.spinner("Loading Pocket Option OTC instruments..."):
            catalogue = load_otc_catalogue(otc_api_key)
        labels = {
            f'{item["name"]} — {item["symbol"]}': item["symbol"]
            for item in catalogue
        }
        selected_label = st.selectbox("Select an open Pocket Option OTC instrument", list(labels.keys()))
        symbol = labels[selected_label]
        st.caption(f"{len(catalogue)} currently open instruments returned by OTCharts.")
    except Exception as exc:
        st.error(f"Could not load Pocket Option OTC instruments: {exc}")
        st.info(
            "If the response is HTTP 402, this is an OTCharts account-plan restriction. "
            "It is not fixed by changing the Streamlit code or repeatedly retrying."
        )

st.subheader("Market analysis")
st.write(
    "The system requests a completed one-minute candle window, checks data quality, "
    "then calculates the deterministic technical signal. Gemini and Groq review the "
    "same verified snapshot only after the technical analysis succeeds."
)

if "pocket_history" not in st.session_state:
    st.session_state.pocket_history = []

if st.button("Analyze selected Pocket Option OTC asset", type="primary", disabled=not bool(symbol)):
    try:
        with st.spinner("Fetching OTC candles and validating the data..."):
            result = analyze_otcharts_mode(otc_api_key, symbol, 60)
        with st.spinner("Requesting optional Gemini and Groq reviews..."):
            result["ai_review"] = review_signal_with_models(
                result,
                gemini_key=gemini_key,
                groq_key=groq_key,
                gemini_model=gemini_model,
                groq_model=groq_model,
            )
        st.session_state.pocket_history.insert(0, {
            "time": datetime.now(timezone.utc).isoformat(),
            "symbol": symbol,
            "result": result,
        })
        st.session_state.pocket_history = st.session_state.pocket_history[:100]
    except Exception as exc:
        st.error(f"Analysis blocked: {exc}")

if st.session_state.pocket_history:
    item = st.session_state.pocket_history[0]
    result = item["result"]
    st.divider()
    st.subheader("Latest technical signal")
    st.title(result["decision"])
    st.write(result["reason"])
    st.caption(
        f'{item["symbol"]} • {result["snapshot"]["observed_at"]} • '
        f'{result["snapshot"]["source"]} • Feed age: '
        f'{result["features"]["feed_age_seconds"]:.0f}s'
    )

    review = result.get("ai_review", {})
    st.subheader("AI review")
    st.metric("Gemini + Groq review", review.get("consensus", "not run").replace("_", " ").title())
    for provider, outcome in review.get("reviews", {}).items():
        with st.expander(f"{provider} — {outcome.get('status', 'unknown').replace('_', ' ').title()}"):
            if outcome.get("status") == "ok":
                st.write(f"Assessment: **{outcome['verdict']}**")
                st.write(outcome["summary"])
                if outcome.get("risk_flags"):
                    st.write("Risk flags:")
                    for flag in outcome["risk_flags"]:
                        st.write(f"- {flag}")
            elif outcome.get("status") == "unavailable":
                st.warning(outcome.get("message", "Review unavailable."))
            else:
                st.caption("No API key configured; this reviewer was skipped.")
    st.caption(review.get("note", "AI reviews are optional."))

    with st.expander("Technical indicators and data quality"):
        st.json(result["features"])

    st.subheader("Recent signal history")
    st.dataframe([
        {
            "UTC": row["time"],
            "Instrument": row["symbol"],
            "Signal": row["result"]["decision"],
            "AI review": row["result"].get("ai_review", {}).get("consensus", "not run"),
            "Price": row["result"]["snapshot"]["price"],
        }
        for row in st.session_state.pocket_history
    ], use_container_width=True, hide_index=True)

st.divider()
st.markdown("**System safeguards**")
st.write(
    "Pocket Option OTC quotes are broker-generated and are not interchangeable with real-market FX prices. "
    "OTCharts documents that Pocket Option candle timestamps use a UTC+2 venue clock; the connector normalizes "
    "them before freshness checks. Closed instruments are excluded when the catalogue marks them closed. "
    "Signals are blocked for stale, malformed, short, or discontinuous candle history. "
    "Gemini and Groq provide independent commentary only; neither can change CALL, PUT, or NO TRADE. "
    "No broker credentials are requested and no trade is placed. Use Demo only."
)
