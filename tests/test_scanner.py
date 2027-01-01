import pytest

import trading_commander.scanner as scanner


def test_scanner_deduplicates_symbols_and_uses_shared_engine(monkeypatch):
    calls = []
    def fake_analyze(key, symbol, **kwargs):
        calls.append(symbol)
        return {
            "decision": "CALL",
            "reason": "aligned test conditions",
            "snapshot": {"price": 1.2, "observed_at": "2026-12-27T00:00:00+00:00"},
            "features": {"feed_age_seconds": 10},
        }
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", fake_analyze)
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc", "po.EURUSD_otc"])
    assert calls == ["po.EURUSD_otc"]
    assert result["requested"] == 1
    assert result["signals"] == 1
    assert result["results"][0]["decision"] == "CALL"


def test_scanner_enforces_provider_free_tier_pair_limit():
    with pytest.raises(ValueError, match="limited to 5"):
        scanner.scan_otc_symbols("secret", [f"po.PAIR{i}_otc" for i in range(6)])


def test_scanner_requires_key_and_symbol():
    with pytest.raises(ValueError, match="API key"):
        scanner.scan_otc_symbols("", ["po.EURUSD_otc"])
    with pytest.raises(ValueError, match="Select at least one"):
        scanner.scan_otc_symbols("secret", [])


def test_scanner_blocks_non_pocket_option_symbol_without_provider_call(monkeypatch):
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", lambda *args: pytest.fail("must not call feed"))
    result = scanner.scan_otc_symbols("secret", ["EURUSD"])
    assert result["results"][0]["decision"] == "BLOCKED"

def test_scanner_ranks_fresher_valid_signals_first(monkeypatch):
    def fake_analyze(key, symbol, **kwargs):
        age = 8 if symbol.endswith("EURUSD_otc") else 40
        return {
            "decision": "CALL", "reason": "test",
            "snapshot": {"price": 1.0, "observed_at": "2026-12-27T00:00:00+00:00"},
            "features": {"feed_age_seconds": age},
        }
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", fake_analyze)
    result = scanner.scan_otc_symbols("secret", ["po.GBPUSD_otc", "po.EURUSD_otc"])
    assert result["results"][0]["symbol"] == "po.EURUSD_otc"

def test_scanner_counts_no_trade_reasons_and_missing_data(monkeypatch):
    def fake_analyze(key, symbol, **kwargs):
        if symbol.endswith("EURUSD_otc"):
            return {"decision": "NO TRADE", "reason": "Volatility filter blocked", "snapshot": {"price": 1.0, "observed_at": "2026-12-27T00:00:00+00:00"}, "features": {"feed_age_seconds": 5}}
        raise RuntimeError("provider timeout")
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", fake_analyze)
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc", "po.GBPUSD_otc"])
    assert result["no_trade_reasons"] == [{"reason": "Volatility filter blocked", "count": 1}]
    assert result["blocked_or_missing"] == 1


def test_scanner_classifies_otcfeed_daily_chart_limit_separately(monkeypatch):
    def denied(*args, **kwargs):
        raise RuntimeError("OTCFeed denied request (HTTP 403). Free plan: 5 charts a day. Today you opened 5.")
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", denied)
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"])
    assert result["results"][0]["decision"] == "QUOTA EXCEEDED"
    assert result["quota_blocked"] is True
    assert result["issue_counts"] == {"QUOTA EXCEEDED": 1}
    assert result["no_trade_reasons"] == []


def test_scanner_classifies_non_quota_403_as_plan_restriction(monkeypatch):
    def denied(*args, **kwargs):
        raise RuntimeError("OTCFeed denied request (HTTP 403). This endpoint is not included in your plan.")
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", denied)
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"])
    assert result["results"][0]["decision"] == "PLAN RESTRICTION"
    assert result["quota_blocked"] is False


def test_scanner_passes_relaxed_profile_to_shared_engine(monkeypatch):
    calls = []
    def fake_analyze(key, symbol, entry_mode="standard", **kwargs):
        calls.append(entry_mode)
        return {
            "decision": "NO TRADE", "reason": "test",
            "snapshot": {"price": 1.0, "observed_at": "2026-12-27T00:00:00+00:00"},
            "features": {"feed_age_seconds": 2},
        }
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", fake_analyze)
    scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"], entry_mode="relaxed_test")
    assert calls == ["relaxed_test"]


def _analysis_result(provider_requests=1, data_source_key="primary"):
    return {
        "decision": "NO TRADE",
        "reason": "test snapshot",
        "snapshot": {"price": 1.1, "observed_at": "2026-12-28T12:00:00+00:00"},
        "features": {"feed_age_seconds": 5},
        "provider_requests": provider_requests,
        "data_source_key": data_source_key,
    }


def test_scanner_counts_one_request_for_primary_success(monkeypatch):
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", lambda *a, **k: _analysis_result(1, "primary"))
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"])
    assert result["requests_used"] == 1
    assert result["results"][0]["data_source_key"] == "primary"


def test_scanner_counts_two_requests_for_secondary_key_success(monkeypatch):
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", lambda *a, **k: _analysis_result(2, "secondary"))
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"], secondary_api_key="secondary")
    assert result["requests_used"] == 2
    assert result["results"][0]["data_source_key"] == "secondary"


def test_scanner_counts_both_requests_when_secondary_failover_fails(monkeypatch):
    def failed_failover(*args, **kwargs):
        raise RuntimeError(
            "Primary key quota exhausted; secondary key attempt failed: secondary connection timeout"
        )
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", failed_failover)
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"], secondary_api_key="secondary")
    assert result["requests_used"] == 2
    assert result["results"][0]["decision"] == "QUOTA EXCEEDED"
    assert result["quota_blocked"] is True


def test_scanner_counts_only_primary_request_when_generic_auth_error_occurs(monkeypatch):
    def auth_error(*args, **kwargs):
        raise RuntimeError("OTCFeed rejected the API key (HTTP 401).")
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", auth_error)
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"], secondary_api_key="secondary")
    assert result["requests_used"] == 1
    assert result["results"][0]["decision"] == "AUTH ERROR"


def test_scanner_counts_only_primary_request_when_non_quota_403_occurs(monkeypatch):
    def plan_error(*args, **kwargs):
        raise RuntimeError("OTCFeed denied request (HTTP 403). Endpoint unavailable on this plan.")
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", plan_error)
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"], secondary_api_key="secondary")
    assert result["requests_used"] == 1
    assert result["results"][0]["decision"] == "PLAN RESTRICTION"


@pytest.mark.parametrize(
    "detail,expected_decision,expected_code,retryable",
    [
        ("OTCFeed daily request or instrument limit reached (HTTP 429, daily_quota_exceeded)", "QUOTA EXCEEDED", "QUOTA_EXHAUSTED", False),
        ("OTCFeed per-minute rate limit reached (rate_limited, HTTP 429). Respect Retry-After.", "RATE LIMITED", "RATE_LIMITED", True),
        ("OTCFeed returned an unclassified HTTP 429 (provider code: unknown)", "RATE LIMIT UNKNOWN", "UNCLASSIFIED_HTTP_429", False),
        ("OTCFeed returned quota exceeded without a daily quota code", "NO DATA", "UNKNOWN_PROVIDER_ERROR", False),
        ("Primary key quota exhausted; secondary key attempt failed: timeout", "QUOTA EXCEEDED", "QUOTA_EXHAUSTED", False),
        ("OTCFeed rejected the API key (HTTP 401)", "AUTH ERROR", "AUTHENTICATION_FAILED", False),
        ("OTCFeed denied request (HTTP 403). Endpoint unavailable on this plan.", "PLAN RESTRICTION", "PLAN_RESTRICTED", False),
        ("OTCFeed connection timeout", "PROVIDER UNAVAILABLE", "PROVIDER_UNAVAILABLE", True),
        ("OTCFeed returned malformed candle", "INVALID DATA", "INVALID_MARKET_DATA", False),
        ("Unexpected provider response", "NO DATA", "UNKNOWN_PROVIDER_ERROR", False),
    ],
)
def test_scanner_emits_stable_provider_error_taxonomy(
    monkeypatch, detail, expected_decision, expected_code, retryable
):
    def fail(*args, **kwargs):
        raise RuntimeError(detail)
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", fail)
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"], secondary_api_key="secondary")
    row = result["results"][0]
    assert row["decision"] == expected_decision
    assert row["error_code"] == expected_code
    assert row["error_category"] == expected_decision
    assert row["retryable_on_later_cycle"] is retryable


def test_scanner_attaches_non_predictive_quality_and_payout_provenance(monkeypatch):
    def fake_analyze(*args, **kwargs):
        return {
            "decision": "CALL", "reason": "test",
            "snapshot": {"price": 1.1, "observed_at": "2026-12-29T00:00:00+00:00"},
            "features": {"feed_age_seconds": 20, "completed_bars": 100,
                         "missing_intervals": 0, "data_validated": True},
        }
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", fake_analyze)
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"],
        payout_by_symbol={"po.EURUSD_otc": {"value": 92, "observed_at": "2026-12-29T00:00:00+00:00"}})
    row = result["results"][0]
    assert row["data_quality"]["status"] == "PASS"
    assert row["data_quality"]["is_predictive_score"] is False
    assert row["payout_rate"] == 92
    assert row["payout_source"] == "OTCFeed public catalogue"
    assert row["payout_observed_at"] == "2026-12-29T00:00:00+00:00"


def test_scanner_classifies_invalid_technical_features_as_invalid_market_data(monkeypatch):
    def invalid(*args, **kwargs):
        raise RuntimeError("Signal feature validation failed: RSI must be finite.")
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", invalid)
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"])
    row = result["results"][0]
    assert row["decision"] == "INVALID DATA"
    assert row["error_code"] == "INVALID_MARKET_DATA"
    assert row["retryable_on_later_cycle"] is False


def test_scanner_classifies_short_contiguous_suffix_as_recoverable_and_reports_progress(monkeypatch):
    detail = (
        "OTCFeed candle continuity failure: po.EURUSD_otc; latest continuous segment has "
        "18 completed candles (minimum 30); received 97; 1 discontinuity; 3 missing minute(s)."
    )
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", lambda *a, **k: (_ for _ in ()).throw(RuntimeError(detail)))
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"])
    row = result["results"][0]
    assert row["decision"] == "DATA RECOVERY"
    assert row["error_code"] == "CANDLE_CONTINUITY_RECOVERY"
    assert row["retryable_on_later_cycle"] is True
    assert row["continuity_progress"] == {"available": 18, "required": 30, "remaining": 12}


def test_scanner_does_not_classify_other_invalid_data_as_recoverable(monkeypatch):
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("OTCFeed returned malformed candle")))
    result = scanner.scan_otc_symbols("secret", ["po.EURUSD_otc"])
    row = result["results"][0]
    assert row["error_code"] == "INVALID_MARKET_DATA"
    assert row["retryable_on_later_cycle"] is False


def test_scanner_counts_single_request_when_using_secondary_after_primary_quota(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("Secondary key attempt failed: OTCFeed candle continuity failure: latest continuous segment has 18 completed candles (minimum 30)")
    monkeypatch.setattr(scanner, "analyze_otcfeed_mode", fail)
    result = scanner.scan_otc_symbols(
        "primary", ["po.EURUSD_otc"], secondary_api_key="secondary",
        primary_quota_exhausted=True,
    )
    row = result["results"][0]
    assert result["requests_used"] == 1
    assert row["error_code"] == "CANDLE_CONTINUITY_RECOVERY"
    assert row["continuity_progress"]["remaining"] == 12
