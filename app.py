from datetime import datetime, timezone
import json

import streamlit as st
from pydantic import ValidationError

from trading_commander.consensus import evaluate_consensus
from trading_commander.prompts import build_assessment_prompt
from trading_commander.schemas import MarketSnapshot, ModelAssessment

st.set_page_config(page_title="AI Trading Commander V1", layout="wide")
st.title("AI Trading Commander V1")
st.caption("Research-only prototype | Manual AI Consensus Mode | 1-minute horizon")
st.warning(
    "No broker connection or order placement. This prototype does not establish "
    "profitability or predict market outcomes."
)

st.subheader("1. Market snapshot")
with st.form("snapshot_form"):
    left, right = st.columns(2)
    with left:
        snapshot_id = st.text_input("Snapshot ID", "demo-001")
        symbol = st.text_input("Symbol", "EURUSD")
        asset_class = st.selectbox(
            "Asset class", ["forex", "crypto", "commodities", "equities", "indices"]
        )
        price = st.number_input("Observed price", min_value=0.000001, value=1.175)
    with right:
        source = st.text_input("Data source", "manual-demo")
        observed_at = st.text_input(
            "Observed at (ISO 8601 with timezone)",
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        verified = st.checkbox("I independently verified this quote", value=False)
        is_otc = st.checkbox("OTC instrument", value=False)
    submitted = st.form_submit_button("Create snapshot")

if submitted:
    try:
        market_snapshot = MarketSnapshot(
            snapshot_id=snapshot_id, symbol=symbol, asset_class=asset_class,
            price=price, source=source, observed_at=observed_at,
            verified=verified, is_otc=is_otc,
        )
        st.session_state["market_snapshot"] = market_snapshot.model_dump(mode="json")
        st.success("Snapshot created. Use this exact snapshot for both independent reviews.")
    except (ValidationError, ValueError) as exc:
        st.error(f"Snapshot validation failed: {exc}")

snapshot_data = st.session_state.get("market_snapshot")
if snapshot_data:
    market_snapshot = MarketSnapshot.model_validate(snapshot_data)
    st.subheader("2. Send the same prompt to ChatGPT and Claude")
    prompt = build_assessment_prompt(market_snapshot)
    st.code(prompt, language="text")
    st.download_button(
        "Download prompt", prompt, file_name="market_assessment_prompt.txt",
        mime="text/plain",
    )

    st.subheader("3. Paste both JSON assessments")
    left, right = st.columns(2)
    with left:
        chatgpt_text = st.text_area("ChatGPT JSON", height=190)
    with right:
        claude_text = st.text_area("Claude JSON", height=190)

    if st.button("Evaluate consensus"):
        try:
            chatgpt = ModelAssessment.model_validate(json.loads(chatgpt_text))
            claude = ModelAssessment.model_validate(json.loads(claude_text))
            result = evaluate_consensus(market_snapshot, chatgpt, claude)
            st.subheader("Consensus result")
            st.metric("Decision", result.decision.value)
            st.write(result.reason)
            st.json(result.model_dump(mode="json"))
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            st.error(f"Assessment validation failed: {exc}")

st.divider()
st.caption(
    "Experimental research software. Model confidence is not a calibrated win "
    "probability. Do not use real money based on unvalidated outputs."
)
