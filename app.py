from __future__ import annotations

from datetime import datetime, timezone
import streamlit as st

from trading_commander.ai_review import review_signal_with_models
from trading_commander.free_engine import analyze_otcfeed_mode
from trading_commander.otcfeed import get_pocket_option_catalogue

st.set_page_config(page_title="AI Trading Commander • Pocket Option", page_icon="📈", layout="wide")
st.title("AI Trading Commander")
st.caption("Pocket Option OTC only • OTCFeed market data • Gemini + Groq review • manual execution only")
st.warning(
    "Demo and research only. No Pocket Option login, account access, or order execution. "
    "Signals are experimental and have no verified win rate."
)


def secret(*names: str) -> str:
    for name in names:
        value = st.secrets.get(name, "")
        if value:
            return str(value).strip()
    return ""


@st.cache_data(ttl=1800, show_spinner=False)
def load_otc_catalogue():
    return get_pocket_option_catalogue()


with st.sidebar:
    st.header("Pocket Option OTC")
    otcfeed_key = secret("OTCFEED_API_KEY")
    gemini_key = secret("GEMINI_API_KEY", "GOOGLE_API_KEY")
    groq_key = secret("GROQ_API_KEY")
    gemini_model = secret("GEMINI_MODEL") or "gemini-2.5-flash"
    groq_model = secret("GROQ_MODEL") or "openai/gpt-oss-20b"

    st.caption("Data source: OTCFeed Pocket Option OTC")
    st.caption("Analysis timeframe: completed 1-minute candles")
    st.caption("Free tier: 5 different pairs/day, 50 requests/day, no live stream")
    st.caption("Execution: manual only")
    st.divider()
    st.subheader("AI reviewers")
    st.write(f"Gemini: {'Connected key found' if gemini_key else 'Not configured'}")
    st.write(f"Groq: {'Connected key found' if groq_key else 'Not configured'}")
    st.caption("AI reviews are optional commentary and cannot override the technical engine.")

catalogue = []
symbol = None
if not otcfeed_key:
    st.error("OTCFeed API key not found.")
    st.markdown("Create a free key at https://otcfeed.com/signup, then add OTCFEED_API_KEY in Streamlit → Settings → Secrets.")
else:
    try:
        with st.spinner("Loading Pocket Option OTC instrument catalogue..."):
            catalogue = load_otc_catalogue()
        labels = {
            f'{item["name"]} — {item["symbol"]}': item["symbol"]
            for item in catalogue
        }
        selected_label = st.selectbox("Select an open Pocket Option OTC instrument", list(labels.keys()))
        symbol = labels[selected_label]
        st.caption(f"{len(catalogue)} Pocket Option OTC instruments listed. The free API allows candle access to 5 different pairs per UTC day.")
    except Exception as exc:
        st.error(f"Could not load Pocket Option OTC instruments: {exc}")

st.subheader("Market analysis")
st.write(
    "The system requests completed one-minute OTC candles, validates their timestamps, continuity and OHLC values, "
    "then calculates the deterministic technical signal. Gemini and Groq review the same verified snapshot only "
    "after technical analysis succeeds. The free data plan does not provide a live streaming connection."
)

if "pocket_history" not in st.session_state:
    st.session_state.pocket_history = []

if st.button("Analyze selected Pocket Option OTC asset", type="primary", disabled=not bool(symbol)):
    try:
        with st.spinner("Fetching OTC candles and validating data..."):
            result = analyze_otcfeed_mode(otcfeed_key, symbol)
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
    payout = result["features"].get("payout")
    if payout is not None:
        st.metric("Current payout", f"{payout}%")

    diagnostics = result.get("diagnostics")
    if diagnostics:
        with st.expander("Why this decision? — signal diagnostics", expanded=result["decision"] == "NO TRADE"):
            st.write("**CALL setup:** " + ("All technical conditions passed." if diagnostics["call_conditions_met"] else "Not all conditions passed."))
            if diagnostics["call_failed_conditions"]:
                for condition in diagnostics["call_failed_conditions"]:
                    st.write(f"- CALL: {condition}")
            st.write("**PUT setup:** " + ("All technical conditions passed." if diagnostics["put_conditions_met"] else "Not all conditions passed."))
            if diagnostics["put_failed_conditions"]:
                for condition in diagnostics["put_failed_conditions"]:
                    st.write(f"- PUT: {condition}")
            st.write("**Volatility filter:** " + ("Blocked the signal." if diagnostics["volatility_blocked"] else "Passed."))
            if diagnostics["volatility_blocked"]:
                st.warning("14-candle range exceeded the 0.8% limit.")
            if result["decision"] != "NO TRADE":
                st.success("The selected direction passed all entry conditions.")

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
            "Reason": row["result"].get("reason", ""),
            "AI review": row["result"].get("ai_review", {}).get("consensus", "not run"),
            "Price": row["result"]["snapshot"]["price"],
        }
        for row in st.session_state.pocket_history
    ], use_container_width=True, hide_index=True)

st.divider()
st.markdown("**System safeguards**")
st.write(
    "OTCFeed is an independent third-party data provider, not Pocket Option's official API. "
    "Its free plan allows up to five different Pocket Option pairs per day and 50 API requests per day; "
    "it does not include live streaming. The connector uses UTC candle-open timestamps, excludes incomplete candles, "
    "and blocks stale or discontinuous data. Compare prices and candle closes with Pocket Option Demo before relying "
    "on any analysis. Gemini and Groq provide commentary only; neither can change CALL, PUT, or NO TRADE. "
    "No broker credentials are requested and no trade is placed. Use Demo only."
)
