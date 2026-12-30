from __future__ import annotations

# Streamlit Cloud may execute app.py without installing this src-layout package.
# Add the repository's src directory before importing trading_commander modules.
from pathlib import Path
import sys

_SRC_DIR = str(Path(__file__).resolve().parent / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from datetime import datetime, timezone
import csv
import io
import streamlit as st

from trading_commander.ai_review import review_signal_with_models
from trading_commander.free_engine import analyze_otcfeed_mode, AUTO_ENTRY_MODE
from trading_commander.otcfeed import get_pocket_option_catalogue, test_otcfeed_api_key
from trading_commander.scanner import scan_otc_symbols
from trading_commander.pair_priority import rank_selected_pairs
from trading_commander.signal_journal import new_signal, set_outcome, summarize
from trading_commander.paper_trading import PAPER_ACCOUNT_SCHEMA_VERSION, new_paper_account, migrate_paper_account, account_summary, open_paper_trades, settle_due_trades, normalize_payout_rate
from trading_commander.performance import performance_summary, confidence_calibration_summary
from trading_commander.signal_quality import analyze_signal_quality
from trading_commander.signal_confidence import signal_confidence_index
from trading_commander.request_budget import PAPER_DAILY_REQUEST_BUDGET, has_auto_request_reserve
from trading_commander.paper_session import reset_virtual_account_state


_UI_AR_TRANSLATIONS = {
    "Application language":"لغة واجهة التطبيق","AI model response language":"لغة واجهة التطبيق",
    "Primary key first • secondary key failover only on explicit quota responses • provider-wide limits may still apply":"تُستخدم المفاتيح الأساسية أولاً، والاحتياطي عند تجاوز الحصة فقط؛ وقد تسري حدود عامة على مزود الخدمة.",
    "Paper trading: automatic virtual only • Broker orders: disabled":"التداول الورقي افتراضي وآلي فقط • أوامر الوسيط معطلة",
    "Connected key found":"تم العثور على مفتاح اتصال","Not configured":"غير مُعد",
    "OTCFeed API key not found.":"لم يتم العثور على مفتاح OTCFeed API.",
    "The scanner becomes available when the OTCFeed key and instrument catalogue are available.":"سيصبح الماسح متاحاً عند توفير مفتاح OTCFeed وقائمة الأدوات.",
    "Run one-time OTC scan":"تشغيل فحص OTC لمرة واحدة",
    "Choose OTC instruments to scan (maximum 5)":"اختر أدوات OTC للفحص (بحد أقصى 5)",
    "Create a free key at https://otcfeed.com/signup, then add OTCFEED_API_KEY in Streamlit → Settings → Secrets.":"أنشئ مفتاحاً مجانياً من https://otcfeed.com/signup، ثم أضف OTCFEED_API_KEY في Streamlit ← Settings ← Secrets.",
    "Select an open Pocket Option OTC instrument":"اختر أداة OTC متاحة من Pocket Option",
    "OTC payout table • latest catalogue snapshot":"جدول عوائد OTC • أحدث نسخة من قائمة الأدوات",
    "Pair":"الأداة","Payout":"نسبة العائد","At least 92%":"92% أو أكثر","Status":"الحالة",
    "Unavailable":"غير متاح","Unknown":"غير معروف","Yes":"نعم","No":"لا",
    "Pairs currently listed at 92% or higher":"عدد الأدوات المدرجة بعائد 92% أو أكثر",
    "Test secondary OTCFeed key (1 request)":"اختبار مفتاح OTCFeed الاحتياطي (طلب واحد)",
    "Continuity":"استمرارية البيانات","PASS":"اجتاز","GAP / ISSUE":"فجوة / مشكلة",
    "Missing minutes":"الدقائق المفقودة","Duplicate timestamps":"الطوابع الزمنية المكررة","Unaligned timestamps":"طوابع زمنية غير متوافقة",
    "Instrument":"الأداة","Decision":"القرار","Error code":"رمز الخطأ","Price":"السعر","Feed age (s)":"عمر البيانات (ثانية)",
    "Data quality":"جودة البيانات","Quality checks":"فحوص الجودة","Payout source":"مصدر العائد","Payout observed at":"وقت رصد العائد","Reason":"السبب",
    "Why the scanner returned NO TRADE":"لماذا أعاد الماسح قرار NO TRADE","Data/provider diagnostics":"تشخيص البيانات / مزود الخدمة","Count":"العدد",
    "Paper win rate":"نسبة نجاح التداول الورقي","95% Wilson interval":"فاصل ويلسون 95%","Net virtual P/L":"صافي الربح / الخسارة الافتراضي","Virtual ROI":"العائد على الاستثمار الافتراضي",
    "Average win":"متوسط الربح","Average loss":"متوسط الخسارة","Gross profit / loss":"إجمالي الربح / الخسارة","Stake-weighted payout":"متوسط العائد المرجح بحجم الصفقة",
    "Break-even win rate":"نسبة النجاح اللازمة للتعادل","Payout data coverage":"تغطية بيانات العائد","Average win / loss return":"متوسط عائد الربح / الخسارة",
    "Stake sizing & settlement integrity audit":"مراجعة حجم المخاطرة وسلامة تسوية الصفقات","Average winning stake":"متوسط حجم صفقة رابحة","Average losing stake":"متوسط حجم صفقة خاسرة",
    "Loss / win stake ratio":"نسبة حجم الخسارة إلى الربح","Settlement checks":"فحوص التسوية",
    "Confidence index validation by entry-time band":"التحقق من مؤشر الثقة حسب نطاق وقت الدخول",
    "Signal Quality Intelligence • outcome-linked diagnostics":"تحليل جودة الإشارات • تشخيص مرتبط بالنتائج",
    "Indicator contribution analysis (descriptive, not causal)":"تحليل مساهمة المؤشرات (وصفي وليس سببياً)","Chronological stability check":"فحص الاستقرار الزمني",
    "Performance by OTC pair":"الأداء حسب أداة OTC","Closed":"مغلقة","Wins":"رابحة","Losses":"خاسرة","Ties":"تعادل","Win rate":"نسبة النجاح","95% interval":"فاصل 95%",
    "Net P/L":"صافي الربح / الخسارة","Avg win":"متوسط الربح","Avg loss":"متوسط الخسارة","Avg win stake":"متوسط حجم الصفقة الرابحة","Avg loss stake":"متوسط حجم الصفقة الخاسرة",
    "Loss/win stake":"نسبة الخسارة إلى الربح","Priority":"الأولوية","Closed W/L":"الرابح / الخاسر المغلق","Wilson lower bound":"الحد الأدنى لويلسون",
    "Break-even":"نقطة التعادل","Conservative edge":"الميزة المحافظة","Net ROI":"صافي العائد على الاستثمار","Payout coverage":"تغطية العائد",
    "Virtual balance":"الرصيد الافتراضي","Closed trades":"الصفقات المغلقة","Wins / losses":"الرابحة / الخاسرة","Simulated win rate":"نسبة النجاح المحاكية",
    "Start automatic paper trading":"بدء التداول الورقي الآلي","Stop automation":"إيقاف التشغيل الآلي","Reset virtual account":"إعادة ضبط الحساب الافتراضي",
    "Download paper-trading journal (CSV)":"تنزيل سجل التداول الورقي (CSV)","Analyze selected Pocket Option OTC asset":"تحليل أداة OTC المحددة من Pocket Option",
    "Recorded signals":"الإشارات المسجلة","Pending":"قيد الانتظار","Verified win rate":"نسبة النجاح المتحقق منها",
    "Select a signal to record its Demo outcome":"اختر إشارة لتسجيل نتيجتها على الحساب التجريبي","Manually verified outcome":"النتيجة التي تم التحقق منها يدوياً",
    "Save verified outcome":"حفظ النتيجة المتحقق منها","Download signal journal (CSV)":"تنزيل سجل الإشارات (CSV)",
    "Latest technical signal":"أحدث إشارة فنية","Entry profile: Standard":"نمط الدخول: القياسي","Current payout":"نسبة العائد الحالية",
    "Why this decision? — signal diagnostics":"لماذا صدر هذا القرار؟ — تشخيص الإشارة","CALL evidence":"أدلة CALL","PUT evidence":"أدلة PUT",
    "AI review":"مراجعة الذكاء الاصطناعي","AI reviewers agreement":"توافق مراجعي الذكاء الاصطناعي","Assessment":"التقييم","Risk flags:":"مؤشرات المخاطر:",
    "Technical indicators and data quality":"المؤشرات الفنية وجودة البيانات","Recent signal history":"سجل الإشارات الأخيرة","System safeguards":"ضوابط أمان النظام",
    "UTC":"التوقيت العالمي UTC","Signal":"الإشارة","Confidence index":"مؤشر الثقة","Confidence basis":"أساس مؤشر الثقة","Timeframe":"الإطار الزمني",
    "Market regime":"حالة السوق","Direction":"الاتجاه","Entry":"الدخول","Stake":"حجم الصفقة","Outcome":"النتيجة","P/L":"الربح / الخسارة","Time":"الوقت",
    "CALL":"CALL","PUT":"PUT","NO TRADE":"NO TRADE","WIN":"رابحة","LOSS":"خاسرة","TIE":"تعادل","PENDING":"قيد الانتظار",
    "UNVERIFIED":"غير متحقق منها","open":"مفتوحة","closed":"مغلقة","unknown":"غير معروف","not run":"لم يتم التشغيل",
    "not_applicable":"لا ينطبق","ok":"ناجح","skipped":"تم التخطي","unavailable":"غير متاح"
}
def ui(en: str, ar: str | None = None) -> str:
    """Translate UI text using the current application language; English is the default."""
    if st.session_state.get("ai_model_response_language", "English") != "العربية":
        return en
    return ar if ar is not None else _UI_AR_TRANSLATIONS.get(en, en)


def _translate_table(rows):
    """Translate table headings and known categorical values without altering numeric data."""
    if hasattr(rows, "rename") and hasattr(rows, "columns"):
        return rows.rename(columns=lambda value: _UI_AR_TRANSLATIONS.get(str(value), str(value)))
    if isinstance(rows, list):
        return [
            {
                _UI_AR_TRANSLATIONS.get(str(key), str(key)): _UI_AR_TRANSLATIONS.get(value, value)
                if isinstance(value, str) else value
                for key, value in row.items()
            } if isinstance(row, dict) else row
            for row in rows
        ]
    return rows


def show_dataframe(rows, **kwargs):
    """Render translated tabular data through Streamlit's dataframe component."""
    st.dataframe(_translate_table(rows), **kwargs)

st.set_page_config(page_title="AI Trading Commander • Pocket Option", page_icon="📈", layout="wide")
st.title(ui("AI Trading Commander", "قائد التداول بالذكاء الاصطناعي"))
st.caption(ui("Pocket Option OTC only • OTCFeed market data • Gemini + Groq review • fully automatic virtual paper trading only", "تداول Pocket Option OTC فقط • بيانات السوق من OTCFeed • مراجعة Gemini وGroq • تداول افتراضي آلي بالكامل فقط"))
st.warning(
    ui("Research simulation only. Paper Trading uses virtual funds; no Pocket Option login or real orders. ", "محاكاة بحثية فقط. يستخدم التداول الورقي أموالاً افتراضية؛ لا يوجد تسجيل دخول إلى Pocket Option أو تنفيذ أوامر حقيقية. ")
    + ui("Results use OTCFeed candles and are not a verified broker win rate.", "تعتمد النتائج على شموع OTCFeed ولا تمثل نسبة نجاح موثقة لدى الوسيط.")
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
    st.header(ui("Pocket Option OTC", "أدوات Pocket Option OTC"))
    model_language_label = st.selectbox(
        ui("Application language", "لغة واجهة التطبيق"),
        options=["English", "العربية"],
        index=0,
        key="ai_model_response_language",
    )
    model_language = "ar" if model_language_label == "العربية" else "en"
    previous_model_language = st.session_state.get("_last_ai_model_language")
    model_language_changed = (
        previous_model_language is not None
        and previous_model_language != model_language
    )
    st.session_state["_last_ai_model_language"] = model_language
    otcfeed_key = secret("OTCFEED_API_KEY")
    otcfeed_key_2 = secret("OTCFEED_API_KEY_2")
    gemini_key = secret("GEMINI_API_KEY", "GOOGLE_API_KEY")
    groq_key = secret("GROQ_API_KEY")
    gemini_model = secret("GEMINI_MODEL") or "gemini-3.5-flash-lite"
    groq_model = secret("GROQ_MODEL") or "openai/gpt-oss-20b"

    st.caption(ui("Data source: OTCFeed Pocket Option OTC", "مصدر البيانات: OTCFeed Pocket Option OTC"))
    st.caption(ui("Analysis timeframe: completed 1-minute candles", "الإطار الزمني للتحليل: شموع مكتملة لمدة دقيقة واحدة"))
    st.caption(ui("Primary key first • secondary key failover only on explicit quota responses • provider-wide limits may still apply"))
    st.caption(ui("Paper trading: automatic virtual only • Broker orders: disabled"))
    st.divider()
    st.subheader(ui("AI reviewers", "مراجعو الذكاء الاصطناعي"))
    st.write(f"Gemini: {'Connected key found' if gemini_key else 'Not configured'}")
    st.write(f"Groq: {'Connected key found' if groq_key else 'Not configured'}")
    st.caption(ui("AI reviews are optional commentary and cannot override the technical engine.", "مراجعات الذكاء الاصطناعي اختيارية ولا يمكنها تغيير قرار المحرك الفني."))

catalogue = []
symbol = None
if not otcfeed_key:
    st.error(ui("OTCFeed API key not found."))
    st.markdown(ui("Create a free key at https://otcfeed.com/signup, then add OTCFEED_API_KEY in Streamlit → Settings → Secrets."))
else:
    try:
        with st.spinner(ui("Loading Pocket Option OTC instrument catalogue...")):
            catalogue = load_otc_catalogue()
        labels = {
            f'{item["name"]} — {item["symbol"]}': item["symbol"]
            for item in catalogue
        }
        selected_label = st.selectbox(ui("Select an open Pocket Option OTC instrument"), list(labels.keys()))
        symbol = labels[selected_label]
        st.caption(f"{len(catalogue)} Pocket Option OTC instruments listed. The free API allows candle access to 5 different pairs per UTC day.")
        payout_rows = []
        for item in catalogue:
            rate = normalize_payout_rate(item.get("payout"))
            payout_rows.append({
                "Pair": item["symbol"],
                "Payout": f"{rate * 100:.0f}%" if rate is not None else "Unavailable",
                "At least 92%": "Yes" if rate is not None and rate >= 0.92 else ("No" if rate is not None else "Unknown"),
                "Status": item.get("status", "unknown"),
            })
        with st.expander(ui("OTC payout table • latest catalogue snapshot"), expanded=False):
            st.caption(ui("Payouts are supplied by OTCFeed's public catalogue. This table may be cached for up to 30 minutes; values can change and are not guaranteed execution returns."))
            show_dataframe(payout_rows, use_container_width=True, hide_index=True)
            valid_rates = [normalize_payout_rate(item.get("payout")) for item in catalogue]
            valid_rates = [rate for rate in valid_rates if rate is not None]
            if valid_rates:
                st.metric(ui("Pairs currently listed at 92% or higher"), f"{sum(rate >= 0.92 for rate in valid_rates)} / {len(valid_rates)}")

    except Exception as exc:
        st.error(f"Could not load Pocket Option OTC instruments: {exc}")

st.subheader(ui("Secondary OTCFeed key diagnostic", "فحص مفتاح OTCFeed الاحتياطي"))
st.caption(
    "The secondary key is used automatically for market data only after the primary key returns HTTP 429. "
    "This button separately checks the secondary key with one read-only request."
)
if otcfeed_key_2:
    diagnostic_symbol = symbol or (catalogue[0]["symbol"] if catalogue else None)
    if st.button(ui("Test secondary OTCFeed key (1 request)"), disabled=not bool(diagnostic_symbol)):
        try:
            with st.spinner(ui("Testing the secondary key with one Pocket Option OTC candle request...")):
                diagnostic = test_otcfeed_api_key(otcfeed_key_2, diagnostic_symbol)
            st.success(
                f"Secondary key authenticated • {diagnostic['symbol']} • "
                f"{diagnostic['completed_candles']} completed candles returned."
            )
            st.caption(f"Latest completed candle: {diagnostic['latest_completed_utc']} UTC")
            quality_cols = st.columns(4)
            quality_cols[0].metric(ui("Continuity"), "PASS" if diagnostic["continuity_valid"] else "GAP / ISSUE")
            quality_cols[1].metric(ui("Missing minutes"), diagnostic["missing_minutes"])
            quality_cols[2].metric(ui("Duplicate timestamps"), diagnostic["duplicate_timestamps"])
            quality_cols[3].metric(ui("Unaligned timestamps"), diagnostic["unaligned_timestamps"])
            if not diagnostic["continuity_valid"]:
                st.warning(
                    "Secondary key authenticated, but its returned sample is not continuous. "
                    "Do not use this sample for a signal; no candles were fabricated."
                )
            else:
                st.info(ui("The returned sample passed timestamp continuity checks. This is a limited 30-candle diagnostic, not a full market-history guarantee."))
        except Exception as exc:
            st.error(f"Secondary key test failed: {exc}")
else:
    st.info(ui("Secondary key not detected. Add OTCFEED_API_KEY_2 in Streamlit Secrets to enable the one-request test."))

st.subheader(ui("Market analysis", "تحليل السوق"))
st.write(
    "The system requests completed one-minute OTC candles, validates their timestamps, continuity and OHLC values, "
    "then calculates the deterministic technical signal. Gemini and Groq review the same verified snapshot only "
    "after technical analysis succeeds. The free data plan does not provide a live streaming connection."
)

if "pocket_history" not in st.session_state:
    st.session_state.pocket_history = []
if "signal_journal" not in st.session_state:
    st.session_state.signal_journal = []
if "paper_account" not in st.session_state:
    st.session_state.paper_account = new_paper_account(1000.0)
elif st.session_state.paper_account.get("schema_version") != PAPER_ACCOUNT_SCHEMA_VERSION:
    try:
        st.session_state.paper_account = migrate_paper_account(st.session_state.paper_account)
    except ValueError as exc:
        st.session_state.paper_auto_enabled = False
        st.error(f"Virtual account migration blocked safely: {exc}")
if "paper_auto_enabled" not in st.session_state:
    st.session_state.paper_auto_enabled = False
if "paper_api_calls" not in st.session_state:
    st.session_state.paper_api_calls = 0
if "paper_api_day" not in st.session_state:
    st.session_state.paper_api_day = datetime.now(timezone.utc).date().isoformat()
if "paper_last_error" not in st.session_state:
    st.session_state.paper_last_error = ""
if "paper_scan_cursor" not in st.session_state:
    st.session_state.paper_scan_cursor = 0
if "paper_recovery_symbol" not in st.session_state:
    st.session_state.paper_recovery_symbol = ""
if "paper_recovery_attempts" not in st.session_state:
    st.session_state.paper_recovery_attempts = 0
if "paper_recovery_progress" not in st.session_state:
    st.session_state.paper_recovery_progress = None
if "paper_primary_quota_exhausted" not in st.session_state:
    st.session_state.paper_primary_quota_exhausted = False
if "paper_last_cycle_minute" not in st.session_state:
    st.session_state.paper_last_cycle_minute = ""


# V2 scanner is deliberately user-triggered: the OTCFeed free plan has strict
# daily pair/request limits and does not provide a continuous live stream.
st.divider()
st.subheader(ui("V2 • OTC market scanner", "الإصدار الثاني • ماسح سوق OTC"))
st.caption(
    "Manual scanner: up to 5 selected Pocket Option OTC pairs per run. "
    "Automatic virtual trading is a separate opt-in module below."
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
    if st.button(ui("Run one-time OTC scan"), disabled=not bool(scan_selection)):
        try:
            selected_symbols = [scan_labels[label] for label in scan_selection]
            with st.spinner(ui("Scanning selected OTC pairs once...")):
                scan_result = scan_otc_symbols(otcfeed_key, selected_symbols, secondary_api_key=otcfeed_key_2, payout_by_symbol={item["symbol"]: {"value": item.get("payout"), "observed_at": item.get("payout_observed_at")} for item in catalogue})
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
        show_dataframe([
            {
                "Instrument": row["symbol"],
                "Decision": row["decision"],
                "Error code": row.get("error_code", ""),
                "Price": row.get("price"),
                "Feed age (s)": row.get("feed_age_seconds"),
                "Data quality": row.get("data_quality", {}).get("status", "UNAVAILABLE"),
                "Quality checks": str(row.get("data_quality", {}).get("checks_passed", 0)) + "/4",
                "Payout source": row.get("payout_source", "unknown"),
                "Payout observed at": row.get("payout_observed_at"),
                "Reason": row["reason"],
            }
            for row in scan_result["results"]
        ], use_container_width=True, hide_index=True)
        if scan_result.get("no_trade_reasons"):
            st.markdown(ui("**Why the scanner returned NO TRADE**"))
            show_dataframe(scan_result["no_trade_reasons"], use_container_width=True, hide_index=True)
        if scan_result.get("issue_counts"):
            st.markdown(ui("**Data/provider diagnostics**"))
            show_dataframe([
                {"Status": status, "Count": count}
                for status, count in scan_result["issue_counts"].items()
            ], use_container_width=True, hide_index=True)
        if scan_result.get("quota_blocked"):
            st.error(ui("OTCFeed quota/plan restriction detected. Stop further scans today to avoid wasting requests."))
        st.caption(scan_result["note"])
else:
    st.info(ui("The scanner becomes available when the OTCFeed key and instrument catalogue are available."))

st.info(ui("AUTO safety policy: Standard entry rules only. Experimental Relaxed Entry is not eligible for automated paper entries until independently validated on out-of-sample OTC data."))

st.divider()
st.subheader(ui("Automated Paper Trading • OTC only", "التداول الورقي الآلي • OTC فقط"))
st.caption(
    f"Automatic virtual entries and settlement while this browser session remains active. "
    f"The app-level safety budget is {PAPER_DAILY_REQUEST_BUDGET} provider requests per UTC day; "
    "OTCFeed may impose lower account/plan limits. One pair is checked per minute; history-based priority rotates through all selected pairs."
)
paper_status = account_summary(st.session_state.paper_account)
performance = performance_summary(st.session_state.paper_account["trades"])
st.markdown(ui("**Statistical performance validation (closed virtual trades only)**", "**التحقق الإحصائي من الأداء (الصفقات الافتراضية المغلقة فقط)**"))
if performance["win_rate"] is None:
    st.info(ui("لا توجد صفقات افتراضية مغلقة بنتائج متحققة بعد؛ لا يمكن حساب نسبة نجاح."))
else:
    stats_cols = st.columns(4)
    stats_cols[0].metric(ui("Paper win rate"), f'{performance["win_rate"]:.1f}%')
    ci = performance["win_rate_ci95"]
    stats_cols[1].metric(ui("95% Wilson interval"), f'{ci[0]:.1f}%–{ci[1]:.1f}%' if ci else "—")
    stats_cols[2].metric(ui("Net virtual P/L"), f'USD {performance["net_pnl"]:.2f}')
    stats_cols[3].metric(ui("Virtual ROI"), f'{performance["roi_pct"]:.2f}%' if performance["roi_pct"] is not None else "—")
    pf = f'{performance["profit_factor"]:.3f}' if performance["profit_factor"] is not None else "unavailable (no recorded losses)"
    st.caption(f'Closed: {performance["closed"]} • W/L/T: {performance["wins"]}/{performance["losses"]}/{performance["ties"]} • '
               f'Expectancy/trade: USD {performance["expectancy_per_trade"]:.3f} • Profit factor: {pf}')
    econ_cols = st.columns(4)
    econ_cols[0].metric(ui("Average win"), f'USD {performance["average_win_pnl"]:.2f}' if performance["average_win_pnl"] is not None else "—")
    econ_cols[1].metric(ui("Average loss"), f'USD {performance["average_loss_pnl"]:.2f}' if performance["average_loss_pnl"] is not None else "—")
    econ_cols[2].metric(ui("Gross profit / loss"), f'USD {performance["gross_profit"]:.2f} / USD {performance["gross_loss"]:.2f}')
    econ_cols[3].metric(ui("Stake-weighted payout"), f'{performance["weighted_average_payout"] * 100:.1f}%' if performance["weighted_average_payout"] is not None else "—")
    econ_cols2 = st.columns(3)
    econ_cols2[0].metric(ui("Break-even win rate"), f'{performance["break_even_win_rate"]:.1f}%' if performance["break_even_win_rate"] is not None else "—")
    econ_cols2[1].metric(ui("Payout data coverage"), f'{performance["payout_coverage_pct"]:.1f}%' if performance["payout_coverage_pct"] is not None else "—")
    econ_cols2[2].metric(ui("Average win / loss return"), (
        f'{performance["average_win_return_pct"]:.1f}% / {performance["average_loss_return_pct"]:.1f}%'
        if performance["average_win_return_pct"] is not None and performance["average_loss_return_pct"] is not None else "—"
    ))
    st.caption(ui("Break-even uses stake-weighted observed payout quotes. Payout coverage shows the share of closed trades with a recorded payout."))
    audit = performance["settlement_audit"]
    st.markdown(ui("**Stake sizing & settlement integrity audit**"))
    audit_cols = st.columns(4)
    audit_cols[0].metric(ui("Average winning stake"), f'USD {performance["average_win_stake"]:.2f}' if performance["average_win_stake"] is not None else "—")
    audit_cols[1].metric(ui("Average losing stake"), f'USD {performance["average_loss_stake"]:.2f}' if performance["average_loss_stake"] is not None else "—")
    audit_cols[2].metric(ui("Loss / win stake ratio"), f'{performance["loss_to_win_stake_ratio"]:.2f}x' if performance["loss_to_win_stake_ratio"] is not None else "—")
    audit_cols[3].metric(ui("Settlement checks"), f'{audit["consistent"]}/{audit["checked"]} consistent')
    if performance["average_win_risk_percent"] is not None and performance["average_loss_risk_percent"] is not None:
        st.caption(f'Average entry risk — wins: {performance["average_win_risk_percent"]:.2f}% • losses: {performance["average_loss_risk_percent"]:.2f}% • unavailable audit rows: {audit["unavailable"]}.')
    else:
        st.caption(f'Settlement audit rows unavailable: {audit["unavailable"]}.')
    if audit["mismatch_count"]:
        st.error(f'P/L settlement audit found {audit["mismatch_count"]} inconsistent closed trade(s). Review the journal before interpreting performance.')
        show_dataframe(audit["mismatches"], use_container_width=True, hide_index=True)
    elif audit["checked"]:
        st.success(ui("Recorded P/L matches the simulator settlement rules for all auditable closed trades."))
    st.warning(performance["reliability"])
    calibration = performance["confidence_calibration"]
    st.markdown(ui("**Confidence index validation by entry-time band**"))
    st.caption(f'{calibration["scored_closed_decisions"]} closed decisions carry a saved entry-time index; {calibration["unscored_closed_decisions"]} older/unscored decisions are excluded. A band needs about {calibration["minimum_recommended_sample_per_band"]} decisions before drawing useful conclusions.')
    show_dataframe(calibration["rows"], use_container_width=True, hide_index=True)
    st.caption(calibration["note"])
    quality = analyze_signal_quality(st.session_state.paper_account["trades"])
    st.markdown(ui("**Signal Quality Intelligence • outcome-linked diagnostics**"))
    st.caption(f'{quality["closed_decisions"]} closed WIN/LOSS decisions analyzed. Ties, open positions and incomplete records are excluded. Segments below 30 decisions are exploratory only.')
    if quality["segments"]:
        show_dataframe(quality["segments"], use_container_width=True, hide_index=True)
    else:
        st.info(ui("Segment analysis will populate as paper trades close with saved entry-time context."))
    st.markdown(ui("**Indicator contribution analysis (descriptive, not causal)**"))
    show_dataframe(quality["indicator_contributions"], use_container_width=True, hide_index=True)
    temporal = quality["chronological_validation"]
    st.markdown(ui("**Chronological stability check**"))
    if temporal["available"]:
        show_dataframe(temporal["windows"], use_container_width=True, hide_index=True)
        st.caption(temporal["method"] + " " + temporal["note"])
    else:
        st.info(temporal["reason"])
    st.caption(quality["limitations"])
    if performance["by_symbol"]:
        st.markdown(ui("**Performance by OTC pair**"))
        pair_rows = []
        for pair, data in performance["by_symbol"].items():
            pair_ci = data["win_rate_ci95"]
            pair_rows.append({
                "Pair": pair, "Closed": data["closed"], "Wins": data["wins"],
                "Losses": data["losses"], "Ties": data["ties"],
                "Win rate": f'{data["win_rate"]:.1f}%' if data["win_rate"] is not None else "—",
                "95% interval": f'{pair_ci[0]:.1f}%–{pair_ci[1]:.1f}%' if pair_ci else "—",
                "Net P/L": f'USD {data["net_pnl"]:.2f}',
                "Avg win": f'USD {data["average_win_pnl"]:.2f}' if data["average_win_pnl"] is not None else "—",
                "Avg loss": f'USD {data["average_loss_pnl"]:.2f}' if data["average_loss_pnl"] is not None else "—",
                "Avg win stake": f'USD {data["average_win_stake"]:.2f}' if data["average_win_stake"] is not None else "—",
                "Avg loss stake": f'USD {data["average_loss_stake"]:.2f}' if data["average_loss_stake"] is not None else "—",
                "Loss/win stake": f'{data["loss_to_win_stake_ratio"]:.2f}x' if data["loss_to_win_stake_ratio"] is not None else "—",
            })
        show_dataframe(pair_rows, use_container_width=True, hide_index=True)
priority_labels = {
    f'{item["name"]} — {item["symbol"]}': item["symbol"]
    for item in catalogue
}
priority_selected = st.session_state.get("v2_scan_selection", [])
priority_symbols = list(dict.fromkeys(priority_labels[label] for label in priority_selected if label in priority_labels))
if priority_symbols:
    priority_view = rank_selected_pairs(priority_symbols, st.session_state.paper_account.get("trades", []))
    st.markdown(ui("**Smart Pair Priority • AUTO scan order**"))
    st.caption(
        f'{priority_view["ranked_count"]} pair(s) evidence-ranked from at least '
        f'{priority_view["min_decisions"]} closed WIN/LOSS trades with payout coverage; '
        f'{priority_view["exploration_count"]} pair(s) remain in fair exploration. '
        "This is historical ordering, not a predicted win probability or a live signal."
    )
    show_dataframe([{
        "Priority": row["priority"], "Pair": row["symbol"], "Status": row["status"],
        "Closed W/L": f'{row["wins"]}/{row["losses"]}',
        "Win rate": f'{row["win_rate_pct"]:.1f}%' if row["win_rate_pct"] is not None else "—",
        "Wilson lower bound": f'{row["wilson_lower_pct"]:.1f}%' if row["wilson_lower_pct"] is not None else "—",
        "Break-even": f'{row["break_even_pct"]:.1f}%' if row["break_even_pct"] is not None else "—",
        "Conservative edge": f'{row["conservative_edge_pct"]:+.1f} pp' if row["conservative_edge_pct"] is not None else "—",
        "Net ROI": f'{row["net_roi_pct"]:+.2f}%' if row["net_roi_pct"] is not None else "—",
        "Payout coverage": f'{row["payout_coverage_pct"]:.0f}%',
    } for row in priority_view["rows"]], use_container_width=True, hide_index=True)

pc1, pc2, pc3, pc4 = st.columns(4)
pc1.metric(ui("Virtual balance"), f'${paper_status["balance"]:.2f}')
pc2.metric(ui("Closed trades"), paper_status["closed"])
pc3.metric(ui("Wins / losses"), f'{paper_status["wins"]} / {paper_status["losses"]}')
pc4.metric(ui("Simulated win rate"), "—" if paper_status["win_rate"] is None else f'{paper_status["win_rate"]:.1f}%')
st.caption(
    f'Adaptive risk now: {paper_status["risk_percent"]:.2f}% per trade • '
    f'Open: {paper_status["open"]}/3 • Daily virtual drawdown: {paper_status["daily_loss_pct"]:.2f}% • '
    f'Automation quota: {st.session_state.paper_api_calls}/{PAPER_DAILY_REQUEST_BUDGET} requests today (UTC).'
)
st.info(
    "Protection: maximum 3 open virtual trades, 3% daily loss stop, pause after 3 consecutive losses, "
    "and 0.25%-1.00% adaptive stake sizing. No martingale. Trades are blocked when OTCFeed does not provide a valid instrument-specific payout."
)
paper_col1, paper_col2, paper_col3 = st.columns(3)
if paper_col1.button(ui("Start automatic paper trading"), disabled=not bool(otcfeed_key and catalogue and st.session_state.get("v2_scan_selection"))):
    st.session_state.paper_auto_enabled = True
    st.session_state.paper_last_error = ""
    st.rerun()
if paper_col2.button(ui("Stop automation")):
    st.session_state.paper_auto_enabled = False
    st.rerun()
if paper_col3.button(ui("Reset virtual account")):
    reset_virtual_account_state(st.session_state, new_paper_account(1000.0))
    st.rerun()

if st.session_state.paper_auto_enabled:
    st.success(ui("Automation enabled for this active browser session. The next scan runs now and repeats every minute."))
else:
    st.caption(ui("Automation is stopped. Start it to begin simulated trading."))
if st.session_state.paper_recovery_symbol:
    recovery = st.session_state.paper_recovery_progress or {}
    available = recovery.get("available", 0)
    required = recovery.get("required", 30)
    remaining = recovery.get("remaining", max(0, required - available))
    st.warning(
        f"Data recovery for {st.session_state.paper_recovery_symbol}: {available}/{required} contiguous completed candles; "
        f"{remaining} more required. Recovery checks: {st.session_state.paper_recovery_attempts}/12. "
        "No signal or virtual entry is allowed until the full window is valid."
    )

@st.fragment(run_every="1m")
def _paper_automation_cycle():
    if not st.session_state.get("paper_auto_enabled"):
        return
    today = datetime.now(timezone.utc).date().isoformat()
    if st.session_state.paper_api_day != today:
        st.session_state.paper_api_day = today
        st.session_state.paper_api_calls = 0
        st.session_state.paper_scan_cursor = 0
        st.session_state.paper_primary_quota_exhausted = False
        st.session_state.paper_recovery_symbol = ""
        st.session_state.paper_recovery_attempts = 0
        st.session_state.paper_recovery_progress = None
        st.session_state.paper_last_cycle_minute = ""
    cycle_minute = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")
    # Streamlit may rerun a fragment within the same minute; never spend twice.
    if st.session_state.paper_last_cycle_minute == cycle_minute:
        return
    st.session_state.paper_last_cycle_minute = cycle_minute
    account = st.session_state.paper_account
    current_risk = account_summary(account)
    if current_risk["paused"]:
        st.session_state.paper_auto_enabled = False
        st.error(ui("Safety pause: ") + current_risk["pause_reason"])
        return
    if not has_auto_request_reserve(st.session_state.paper_api_calls):
        st.session_state.paper_auto_enabled = False
        st.warning(f"Automation stopped: the app's {PAPER_DAILY_REQUEST_BUDGET}-request daily safety budget is exhausted.")
        return
    selected = st.session_state.get("v2_scan_selection", [])
    labels = {
        f'{item["name"]} — {item["symbol"]}': item["symbol"]
        for item in catalogue
    }
    available_symbols = list(dict.fromkeys(labels[label] for label in selected if label in labels))
    if not available_symbols:
        st.session_state.paper_auto_enabled = False
        st.warning(ui("Choose at least one OTC instrument in the V2 scanner to enable automation."))
        return
    # Rank locally from closed paper history, then rotate through the ordered list.
    # This adds zero provider requests and preserves one-pair-per-cycle economics.
    priority = rank_selected_pairs(available_symbols, account.get("trades", []))
    ordered_symbols = priority["ordered_symbols"]
    cursor = int(st.session_state.paper_scan_cursor) % len(ordered_symbols)
    symbol_to_scan = ordered_symbols[cursor]
    st.session_state.paper_scan_cursor = (cursor + 1) % len(ordered_symbols)
    symbols = [symbol_to_scan]
    try:
        # AUTO is permanently pinned to the strict Standard profile; UI/session state cannot relax it.
        mode_value = AUTO_ENTRY_MODE
        with st.spinner(ui("Paper trading: scanning completed OTC candles...")):
            result = scan_otc_symbols(
                otcfeed_key, symbols, entry_mode=mode_value, secondary_api_key=otcfeed_key_2,
                payout_by_symbol={item["symbol"]: {"value": item.get("payout"), "observed_at": item.get("payout_observed_at")} for item in catalogue},
                primary_quota_exhausted=st.session_state.paper_primary_quota_exhausted,
            )
        st.session_state.paper_api_calls += result.get("requests_used", result["requested"])
        has_provider_error = result.get("quota_blocked") or result.get("blocked_or_missing", 0) > 0
        if any("primary key quota exhausted" in str(row.get("reason", "")).lower() for row in result.get("results", [])):
            st.session_state.paper_primary_quota_exhausted = True
        continuity_row = next(
            (row for row in result.get("results", []) if row.get("error_code") == "CANDLE_CONTINUITY_RECOVERY"),
            None,
        )
        continuity_recovery = bool(continuity_row and not result.get("quota_blocked"))
        if has_provider_error and continuity_recovery:
            # Keep the same pair selected during recovery so each later one-minute
            # history refresh can grow its contiguous suffix. Never open a trade.
            if st.session_state.paper_recovery_symbol != symbol_to_scan:
                st.session_state.paper_recovery_symbol = symbol_to_scan
                st.session_state.paper_recovery_attempts = 0
            st.session_state.paper_recovery_attempts += 1
            st.session_state.paper_recovery_progress = continuity_row.get("continuity_progress")
            st.session_state.paper_scan_cursor = cursor
            if st.session_state.paper_recovery_attempts >= 12:
                st.session_state.paper_auto_enabled = False
                st.session_state.paper_last_error = "Continuity recovery paused after 12 checks; no entry was opened."
            else:
                st.session_state.paper_last_error = ""
        elif has_provider_error:
            st.session_state.paper_auto_enabled = False
            st.session_state.paper_last_error = "Provider quota, plan, or non-recoverable data error. Automation stopped safely."
        elif st.session_state.paper_recovery_symbol == symbol_to_scan:
            st.session_state.paper_recovery_symbol = ""
            st.session_state.paper_recovery_attempts = 0
            st.session_state.paper_recovery_progress = None
        price_map = {
            row["symbol"]: {
                "price": row.get("price"),
                "observed_at": row.get("observed_at"),
                "candles": row.get("features", {}).get("completed_candle_closes", []),
            }
            for row in result["results"] if row.get("price") is not None and row.get("observed_at")
        }
        settled = settle_due_trades(account, price_map)
        for row in result["results"]:
            if row.get("decision") in {"CALL", "PUT"}:
                row["signal_confidence"] = signal_confidence_index(row, account.get("trades", []))
        # A partial/failed scan may settle positions with valid fresh quotes, but must never open new ones.
        opened = 0 if has_provider_error else open_paper_trades(account, result["results"])
        account["last_cycle_at"] = datetime.now(timezone.utc).isoformat()
        st.session_state.paper_last_cycle = {
            "opened": opened, "settled": settled, "requested": result["requested"],
            "scanned_symbol": symbol_to_scan,
            "signals": result["signals"], "results": result["results"],
        }
        if continuity_recovery:
            progress = continuity_row.get("continuity_progress") or {}
            st.warning(
                f"Recovering candle continuity for {symbol_to_scan}: "
                f'{progress.get("available", "?")}/{progress.get("required", 30)} contiguous candles; '
                f'{progress.get("remaining", "?")} remaining. '
                f'Check {st.session_state.paper_recovery_attempts}/12. No trade opened.'
            )
        if st.session_state.paper_last_error:
            st.error(st.session_state.paper_last_error)
        st.caption(
            f'Last cycle: {account["last_cycle_at"]} UTC • '
            f'{result["requested"]} data requests • {opened} virtual entries • {settled} settled.'
        )
        show_dataframe([
            {"Pair": row["symbol"], "Signal": row["decision"], "Confidence index": row.get("signal_confidence", {}).get("index"), "Confidence basis": row.get("signal_confidence", {}).get("label", "—"), "Timeframe": row.get("signal_confidence", {}).get("context", {}).get("timeframe_alignment", "—"), "Market regime": row.get("signal_confidence", {}).get("context", {}).get("market_regime", "—"), "Price": row.get("price"), "Reason": row["reason"]}
            for row in result["results"]
        ], use_container_width=True, hide_index=True)
        if account["trades"]:
            show_dataframe([
                {"Time": t["entry_time"], "Pair": t["symbol"], "Direction": t["decision"],
                 "Entry": t["entry_price"], "Stake": t["stake"], "Status": t["status"],
                 "Outcome": t["outcome"], "P/L": t["pnl"]}
                for t in account["trades"][:50]
            ], use_container_width=True, hide_index=True)
    except Exception as exc:
        st.session_state.paper_auto_enabled = False
        st.session_state.paper_last_error = str(exc)
        st.error(ui("Automation stopped after a data/provider error: ") + str(exc))

_paper_automation_cycle()

if st.session_state.paper_account["trades"]:
    paper_csv = io.StringIO()
    paper_fields = ["id", "symbol", "decision", "entry_price", "entry_time", "stake", "risk_percent",
                    "payout_rate", "payout_source", "payout_observed_at", "status", "outcome", "exit_price", "exit_time", "pnl"]
    paper_writer = csv.DictWriter(paper_csv, fieldnames=paper_fields)
    paper_writer.writeheader()
    paper_writer.writerows([{key: trade.get(key) for key in paper_fields} for trade in st.session_state.paper_account["trades"]])
    st.download_button(ui("Download paper-trading journal (CSV)"), paper_csv.getvalue().encode("utf-8-sig"),
                       "paper_trading_journal.csv", "text/csv")

st.info(
    "Standard Balanced uses weighted directional evidence from SMA trend, 5-minute momentum, RSI and 1-minute movement. Small counter-moves receive partial rather than zero support. "
    "Volatility reduces the score gradually rather than applying a fixed hard cutoff. Flat or closely tied evidence returns NO TRADE. "
    "The isolated Relaxed TEST profile retains its separate legacy rules and is not used by AUTO. Demo / virtual mode only."
)

if st.button(ui("Analyze selected Pocket Option OTC asset"), type="primary", disabled=not bool(symbol)):
    try:
        with st.spinner(ui("Fetching OTC candles and validating data...")):
            result = analyze_otcfeed_mode(otcfeed_key, symbol, entry_mode=AUTO_ENTRY_MODE, secondary_api_key=otcfeed_key_2)
        # AI reviews are useful only after the deterministic engine emits a
        # quality-filtered CALL/PUT. Skip all paid/limited AI calls on NO TRADE.
        if result["decision"] in {"CALL", "PUT"}:
            with st.spinner(ui("Requesting optional Gemini and Groq reviews...")):
                result["ai_review"] = review_signal_with_models(
                    result,
                    gemini_key=gemini_key,
                    groq_key=groq_key,
                    gemini_model=gemini_model,
                    groq_model=groq_model,
                    response_language=model_language,
                )
        else:
            result["ai_review"] = {
                "reviews": {
                    "Gemini": {"status": "skipped", "message": "Skipped because the technical engine returned NO TRADE."},
                    "Groq": {"status": "skipped", "message": "Skipped because the technical engine returned NO TRADE."},
                },
                "consensus": "not_applicable",
                "note": "AI reviews are skipped for NO TRADE to conserve API usage. AI models never create or override the technical signal.",
            }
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

# Rebuild the latest AI commentary in the newly selected language from the
# already-validated snapshot. This does not fetch candles or alter CALL/PUT.
if model_language_changed and st.session_state.pocket_history:
    latest_result = st.session_state.pocket_history[0]["result"]
    if latest_result.get("decision") in {"CALL", "PUT"}:
        with st.spinner(ui("Updating the latest AI review in the selected language...")):
            latest_result["ai_review"] = review_signal_with_models(
                latest_result,
                gemini_key=gemini_key,
                groq_key=groq_key,
                gemini_model=gemini_model,
                groq_model=groq_model,
                response_language=model_language,
            )
        st.session_state.pocket_history[0]["result"] = latest_result
    st.session_state["_last_ai_review_language"] = model_language

# Outcomes are manually verified by the user against Pocket Option Demo.
st.divider()
st.subheader(ui("Signal journal • manual outcome verification", "سجل الإشارات • التحقق اليدوي من النتائج"))
journal = st.session_state.signal_journal
metrics = summarize(journal)
m1, m2, m3, m4 = st.columns(4)
m1.metric(ui("Recorded signals"), metrics["total"])
m2.metric(ui("Wins / losses"), str(metrics["wins"]) + " / " + str(metrics["losses"]))
m3.metric(ui("Pending"), metrics["pending"])
m4.metric(ui("Verified win rate"), "Not enough results" if metrics["win_rate"] is None else str(round(metrics["win_rate"], 1)) + "%")
st.caption(ui("Win rate uses only manually confirmed WIN/LOSS results; ties, pending and unverified results are excluded."))
if journal:
    journal_options = {item["symbol"] + " | " + item["decision"] + " | " + item["recorded_at"][:19] + " | " + item["id"][:8]: item["id"] for item in journal}
    chosen_label = st.selectbox(ui("Select a signal to record its Demo outcome"), list(journal_options.keys()))
    chosen_id = journal_options[chosen_label]
    chosen = next(item for item in journal if item["id"] == chosen_id)
    outcomes = ["PENDING", "WIN", "LOSS", "TIE", "UNVERIFIED"]
    outcome = st.selectbox(ui("Manually verified outcome"), outcomes, index=outcomes.index(chosen["outcome"]), key="journal_outcome_choice")
    if st.button(ui("Save verified outcome")):
        st.session_state.signal_journal = [set_outcome(item, outcome) if item["id"] == chosen_id else item for item in journal]
        st.rerun()
    show_dataframe([{key: item[key] for key in ("recorded_at", "symbol", "decision", "price", "outcome", "outcome_recorded_at")} for item in journal], use_container_width=True, hide_index=True)
    output = io.StringIO()
    fields = ["id", "recorded_at", "observed_at", "symbol", "decision", "price", "reason", "outcome", "outcome_recorded_at"]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    writer.writerows(journal)
    st.download_button(ui("Download signal journal (CSV)"), data=output.getvalue().encode("utf-8-sig"), file_name="ai_trading_commander_signal_journal.csv", mime="text/csv")
    st.caption(ui("Journal is session-only at this stage. Download the CSV to preserve your records."))
else:
    st.info(ui("No CALL/PUT signals recorded yet. NO TRADE decisions are not counted as signals.", "لم يتم تسجيل إشارات CALL أو PUT بعد. قرارات NO TRADE لا تُحتسب كإشارات."))

if st.session_state.pocket_history:
    item = st.session_state.pocket_history[0]
    result = item["result"]
    st.divider()
    st.subheader(ui("Latest technical signal", "أحدث إشارة فنية"))
    if result.get("entry_mode") == "relaxed_test":
        st.warning(ui("RELAXED ENTRY • TEST PROFILE"))
    else:
        st.caption(ui("Entry profile: Standard", "نمط الدخول: القياسي"))
    st.title(result["decision"])
    st.write(result["reason"])
    st.caption(
        f'{item["symbol"]} • {result["snapshot"]["observed_at"]} • '
        f'{result["snapshot"]["source"]} • Feed age: '
        f'{result["features"]["feed_age_seconds"]:.0f}s'
    )
    payout = result["features"].get("payout")
    if payout is not None:
        st.metric(ui("Current payout", "نسبة العائد الحالية"), f"{payout}%")

    diagnostics = result.get("diagnostics")
    if diagnostics:
        with st.expander(ui("Why this decision? — signal diagnostics", "لماذا صدر هذا القرار؟ — تشخيص الإشارة"), expanded=result["decision"] == "NO TRADE"):
            if diagnostics.get("rules_version") == "weighted-majority-v2":
                st.caption(ui("Weighted Standard v2 Balanced • small counter-moves reduce support instead of automatically vetoing a direction. Evidence scores are not win probabilities."))
                score_cols = st.columns(3)
                score_cols[0].metric(ui("CALL score"), f'{diagnostics["call_score"]:.2f}/6')
                score_cols[1].metric(ui("PUT score"), f'{diagnostics["put_score"]:.2f}/6')
                score_cols[2].metric(ui("Score margin"), f'{diagnostics["score_margin"]:.2f}')
                st.caption(
                    f'Volatility adjustment: -{diagnostics["volatility_penalty"]:.2f} points • '
                    f'CALL directional inputs: {diagnostics["call_votes"]} • '
                    f'PUT directional inputs: {diagnostics["put_votes"]}'
                )
                st.write(ui("**CALL evidence**", "**أدلة CALL**"))
                st.json(diagnostics.get("call_components", {}))
                st.write(ui("**PUT evidence**", "**أدلة PUT**"))
                st.json(diagnostics.get("put_components", {}))
                if diagnostics.get("failed_conditions"):
                    st.info(ui("Why no trade: ") + " ".join(diagnostics["failed_conditions"]))
            else:
                # Compatibility path for the isolated legacy Relaxed TEST profile.
                st.write("**CALL setup:** " + ("All technical conditions passed." if diagnostics.get("call_conditions_met") else "Not all conditions passed."))
                for condition in diagnostics.get("call_failed_conditions", []):
                    st.write(f"- CALL: {condition}")
                st.write("**PUT setup:** " + ("All technical conditions passed." if diagnostics.get("put_conditions_met") else "Not all conditions passed."))
                for condition in diagnostics.get("put_failed_conditions", []):
                    st.write(f"- PUT: {condition}")
                blocked = bool(diagnostics.get("volatility_blocked", False))
                st.write("**Volatility filter:** " + ("Blocked the signal." if blocked else "Passed."))
                if blocked:
                    st.warning(
                        f"14-bar range {result['features']['range_14_pct']:.3f}% exceeds "
                        f"the {diagnostics.get('range_limit_pct', 0):.2f}% limit."
                    )

    review = result.get("ai_review", {})
    st.subheader(ui("AI review", "مراجعة الذكاء الاصطناعي"))
    st.metric(ui("AI reviewers agreement", "توافق مراجعي الذكاء الاصطناعي"), review.get("consensus", "not run").replace("_", " ").title())
    for provider, outcome in review.get("reviews", {}).items():
        with st.expander(f"{provider} — {outcome.get('status', 'unknown').replace('_', ' ').title()}"):
            if outcome.get("status") == "ok":
                st.write(f"{ui('Assessment', 'التقييم')}: **{outcome['verdict']}**")
                st.write(outcome["summary"])
                if outcome.get("risk_flags"):
                    st.write(ui("Risk flags:", "مؤشرات المخاطر:"))
                    for flag in outcome["risk_flags"]:
                        st.write(f"- {flag}")
            elif outcome.get("status") == "unavailable":
                st.warning(outcome.get("message", "Review unavailable."))
            elif outcome.get("status") == "skipped":
                st.info(outcome.get("message", "Review skipped by the application."))
            else:
                st.caption(ui("No API key configured; this reviewer was skipped."))
    st.caption(review.get("note", "AI reviews are optional."))

    with st.expander(ui("Technical indicators and data quality", "المؤشرات الفنية وجودة البيانات")):
        st.json(result["features"])

    st.subheader(ui("Recent signal history", "سجل الإشارات الأخيرة"))
    show_dataframe([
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
st.markdown(ui("**System safeguards**", "**ضوابط أمان النظام**"))
st.write(
    "OTCFeed is an independent third-party data provider, not Pocket Option's official API. "
    "Its free plan allows up to five different Pocket Option pairs per day and 50 API requests per day; "
    "it does not include live streaming. The connector uses UTC candle-open timestamps, excludes incomplete candles, "
    "and blocks stale or discontinuous data. Compare prices and candle closes with Pocket Option Demo before relying "
    "on any analysis. Gemini and Groq provide commentary only; neither can change CALL or PUT. "
    "No broker credentials are requested and no real trade is placed. Paper positions are virtual simulations only."
)
