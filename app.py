from __future__ import annotations

from datetime import datetime, timezone
import csv
import io
import streamlit as st

from trading_commander.ai_review import review_signal_with_models
from trading_commander.free_engine import analyze_otcfeed_mode
from trading_commander.otcfeed import get_pocket_option_catalogue
from trading_commander.scanner import scan_otc_symbols
from trading_commander.signal_journal import new_signal, set_outcome, summarize
from trading_commander.performance import wilson_interval

st.set_page_config(page_title="AI Trading Commander • Pocket Option", page_icon="📈", layout="wide")
st.title("AI Trading Commander")
st.caption("Pocket Option OTC only • OTCFeed market data • Gemini + Groq + Claude review • manual execution only")
st.warning(
    "Demo and research only. No Pocket Option login, account access, or order execution. "
    "Signals are experimental and have no verified win rate."
)


def secret(*names: str) -> str:
    for name in names:
        try:
            value = st.secrets.get(name, "")
        except Exception:
            # Streamlit raises when no secrets.toml exists (for example in CI).
            # Missing credentials should disable provider calls, not crash the UI.
            value = ""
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
    claude_key = secret("ANTHROPIC_API_KEY")
    gemini_model = secret("GEMINI_MODEL") or "gemini-3.5-flash-lite"
    groq_model = secret("GROQ_MODEL") or "openai/gpt-oss-20b"
    claude_model = secret("CLAUDE_MODEL") or "claude-sonnet-5-6"

    st.caption("Data source: OTCFeed Pocket Option OTC")
    st.caption("Analysis timeframe: completed 1-minute candles")
    st.caption("Free tier: 5 different pairs/day, 50 requests/day, no live stream")
    st.caption("Execution: manual only")
    st.divider()
    st.subheader("AI reviewers")
    st.write(f"Gemini: {'Connected key found' if gemini_key else 'Not configured'}")
    st.write(f"Groq: {'Connected key found' if groq_key else 'Not configured'}")
    st.write("Claude: " + ("Connected key found" if claude_key else "Not configured"))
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
    "then calculates the deterministic technical signal. Gemini, Groq, and Claude review the same verified snapshot only "
    "after technical analysis succeeds. The free data plan does not provide a live streaming connection."
)

if "pocket_history" not in st.session_state:
    st.session_state.pocket_history = []
if "signal_journal" not in st.session_state:
    st.session_state.signal_journal = []


# V2 scanner is deliberately user-triggered: the OTCFeed free plan has strict
# daily pair/request limits and does not provide a continuous live stream.
st.divider()
st.subheader("V2 • OTC market scanner")
st.caption(
    "Scan up to 5 selected Pocket Option OTC pairs in one manual run. "
    "Each pair uses one candle request. No background polling or auto-trading."
)
if catalogue and otcfeed_key:
    scan_labels = {
        f'{item["name"]} — {item["symbol"]}': item["symbol"]
        for item in catalogue
    }
    scan_selection = st.multiselect(
        "Choose OTC instruments to scan (maximum 5)",
        options=list(scan_labels.keys()),
        max_selections=5,
        key="v2_scan_selection",
    )
    if st.button("Run one-time OTC scan", disabled=not bool(scan_selection)):
        try:
            selected_symbols = [scan_labels[label] for label in scan_selection]
            with st.spinner("Scanning selected OTC pairs once..."):
                scan_result = scan_otc_symbols(otcfeed_key, selected_symbols)
            st.session_state["v2_scan_result"] = scan_result
            for row in scan_result["results"]:
                if row["decision"] in {"CALL", "PUT"}:
                    st.session_state.signal_journal.insert(0, new_signal(
                        symbol=row["symbol"], decision=row["decision"], price=row.get("price"),
                        reason=row["reason"], observed_at=row.get("observed_at"),
                    ))
            st.session_state["v2_scan_time"] = datetime.now(timezone.utc).isoformat()
        except Exception as exc:
            st.error(f"Scanner stopped: {exc}")
    if st.session_state.get("v2_scan_result"):
        scan_result = st.session_state["v2_scan_result"]
        st.caption(
            f'Last scan: {st.session_state.get("v2_scan_time", "unknown")} UTC • '
            f'{scan_result["requested"]} pair(s) checked • '
            f'{scan_result["signals"]} experimental signal(s)'
        )
        st.dataframe([
            {
                "Instrument": row["symbol"],
                "Decision": row["decision"],
                "Price": row.get("price"),
                "Feed age (s)": row.get("feed_age_seconds"),
                "Reason": row["reason"],
            }
            for row in scan_result["results"]
        ], use_container_width=True, hide_index=True)
        if scan_result.get("no_trade_reasons"):
            st.markdown("**Why the scanner returned NO TRADE**")
            st.dataframe(scan_result["no_trade_reasons"], use_container_width=True, hide_index=True)
        if scan_result.get("issue_counts"):
            st.markdown("**Data/provider diagnostics**")
            st.dataframe([
                {"Status": status, "Count": count}
                for status, count in scan_result["issue_counts"].items()
            ], use_container_width=True, hide_index=True)
        if scan_result.get("quota_blocked"):
            st.error("OTCFeed quota/plan restriction detected. Stop further scans today to avoid wasting requests.")
        st.caption(scan_result["note"])
else:
    st.info("The scanner becomes available when the OTCFeed key and instrument catalogue are available.")

entry_mode = st.radio(
    "Entry conditions",
    options=["Standard (original)", "Relaxed Entry – TEST"],
    horizontal=True,
    help="Both profiles return CALL or PUT for valid market data. Standard prefers original indicator alignment; Relaxed TEST uses looser rules. Neither is a verified profitable entry.",
    key="entry_mode_choice",
)
selected_entry_mode = "relaxed_test" if entry_mode.startswith("Relaxed") else "standard"
st.warning(
    "CALL/PUT ONLY is active in both profiles: valid market data always produces a directional label. "
    "Standard prefers its original alignment rules and uses a directional vote when they do not align. "
    "Relaxed TEST uses looser conditions. Neither profile confirms a profitable entry. Demo only."
)

if st.button("Analyze selected Pocket Option OTC asset", type="primary", disabled=not bool(symbol)):
    try:
        with st.spinner("Fetching OTC candles and validating data..."):
            result = analyze_otcfeed_mode(otcfeed_key, symbol, entry_mode=selected_entry_mode)
        with st.spinner("Requesting optional Gemini, Groq, and Claude reviews..."):
            result["ai_review"] = review_signal_with_models(
                result,
                gemini_key=gemini_key,
                groq_key=groq_key,
                gemini_model=gemini_model,
                groq_model=groq_model,
                claude_key=claude_key,
                claude_model=claude_model,
            )
        st.session_state.pocket_history.insert(0, {
            "time": datetime.now(timezone.utc).isoformat(),
            "symbol": symbol,
            "result": result,
        })
        if result["decision"] in {"CALL", "PUT"}:
            st.session_state.signal_journal.insert(0, new_signal(
                symbol=symbol, decision=result["decision"], price=result["snapshot"]["price"],
                reason=result["reason"], observed_at=result["snapshot"]["observed_at"],
            ))
        st.session_state.pocket_history = st.session_state.pocket_history[:100]
    except Exception as exc:
        st.error(f"Analysis blocked: {exc}")

# Outcomes are manually verified by the user against Pocket Option Demo.
st.divider()
st.subheader("Signal journal • manual outcome verification")
journal = st.session_state.signal_journal
metrics = summarize(journal)
m1, m2, m3, m4 = st.columns(4)
m1.metric("Recorded signals", metrics["total"])
m2.metric("Wins / losses", str(metrics["wins"]) + " / " + str(metrics["losses"]))
m3.metric("Pending", metrics["pending"])
m4.metric("Verified win rate", "Not enough results" if metrics["win_rate"] is None else str(round(metrics["win_rate"], 1)) + "%")
st.caption("Win rate uses only manually confirmed WIN/LOSS results; ties, pending and unverified results are excluded.")

# Show uncertainty, not just a headline percentage. Wilson intervals remain wide
# for small samples and prevent a handful of wins from looking conclusive.
ci = wilson_interval(metrics["wins"], metrics["losses"])
if ci is None:
    st.info("No statistically evaluable results yet. Record verified Demo outcomes first.")
else:
    st.metric("95% confidence interval (Wilson)", f"{ci[0]:.1f}% – {ci[1]:.1f}%")
    if metrics["decided"] < 30:
        st.warning(f"Small sample: {metrics['decided']} verified wins/losses. The percentage is preliminary; collect at least 30 outcomes before drawing an initial conclusion, and preferably several hundred.")
    else:
        st.caption("The interval describes sampling uncertainty only; it does not guarantee future performance or correct for changing OTC market conditions.")

# Pair-level reporting prevents a strong pair from hiding weak results elsewhere.
pair_rows = []
for pair in sorted({item["symbol"] for item in journal}):
    pair_signals = [item for item in journal if item["symbol"] == pair]
    pair_wins = sum(item["outcome"] == "WIN" for item in pair_signals)
    pair_losses = sum(item["outcome"] == "LOSS" for item in pair_signals)
    pair_ci = wilson_interval(pair_wins, pair_losses)
    pair_n = pair_wins + pair_losses
    pair_rows.append({
        "Pair": pair, "Verified": pair_n, "Wins": pair_wins, "Losses": pair_losses,
        "Win rate": f"{pair_wins / pair_n * 100:.1f}%" if pair_n else "—",
        "95% interval": f"{pair_ci[0]:.1f}%–{pair_ci[1]:.1f}%" if pair_ci else "—",
    })
if pair_rows:
    st.markdown("**Performance by OTC pair**")
    st.dataframe(pair_rows, use_container_width=True, hide_index=True)
if journal:
    journal_options = {item["symbol"] + " | " + item["decision"] + " | " + item["recorded_at"][:19] + " | " + item["id"][:8]: item["id"] for item in journal}
    chosen_label = st.selectbox("Select a signal to record its Demo outcome", list(journal_options.keys()))
    chosen_id = journal_options[chosen_label]
    chosen = next(item for item in journal if item["id"] == chosen_id)
    outcomes = ["PENDING", "WIN", "LOSS", "TIE", "UNVERIFIED"]
    outcome = st.selectbox("Manually verified outcome", outcomes, index=outcomes.index(chosen["outcome"]), key="journal_outcome_choice")
    if st.button("Save verified outcome"):
        st.session_state.signal_journal = [set_outcome(item, outcome) if item["id"] == chosen_id else item for item in journal]
        st.rerun()
    st.dataframe([{key: item[key] for key in ("recorded_at", "symbol", "decision", "price", "outcome", "outcome_recorded_at")} for item in journal], use_container_width=True, hide_index=True)
    output = io.StringIO()
    fields = ["id", "recorded_at", "observed_at", "symbol", "decision", "price", "reason", "outcome", "outcome_recorded_at"]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    writer.writerows(journal)
    st.download_button("Download signal journal (CSV)", data=output.getvalue().encode("utf-8-sig"), file_name="ai_trading_commander_signal_journal.csv", mime="text/csv")
    st.caption("Journal is session-only at this stage. Download the CSV to preserve your records.")
else:
    st.info("No CALL/PUT signals recorded yet. NO TRADE decisions are not counted as signals.")

if st.session_state.pocket_history:
    item = st.session_state.pocket_history[0]
    result = item["result"]
    st.divider()
    st.subheader("Latest technical signal")
    if result.get("entry_mode") == "relaxed_test":
        st.warning("RELAXED ENTRY • TEST PROFILE")
    else:
        st.caption("Entry profile: Standard")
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

    review = result.get("ai_review", {})
    st.subheader("AI review")
    st.metric("AI reviewers consensus", review.get("consensus", "not run").replace("_", " ").title())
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
    "OTCFeed is an independent third-party data provider, not Pocket Option's official API. "
    "Its free plan allows up to five different Pocket Option pairs per day and 50 API requests per day; "
    "it does not include live streaming. The connector uses UTC candle-open timestamps, excludes incomplete candles, "
    "and blocks stale or discontinuous data. Compare prices and candle closes with Pocket Option Demo before relying "
    "on any analysis. Gemini, Groq, and Claude provide commentary only; none can change CALL, PUT, or NO TRADE. "
    "No broker credentials are requested and no trade is placed. Use Demo only."
)
