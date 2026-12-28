import json

import pytest

import trading_commander.ai_review as review
from trading_commander.ai_review import AIReviewError


SAMPLE = {
    "snapshot": {"symbol": "EURUSD_otc"},
    "features": {
        "timeframe_seconds": 60, "price": 1.1, "sma_5": 1.101, "sma_20": 1.099,
        "rsi_14": 60, "change_1m_pct": 0.01, "change_5m_pct": 0.03,
        "range_14_pct": 0.2, "feed_age_seconds": 30, "completed_bars": 100,
    },
    "decision": "CALL",
    "reason": "Test technical alignment",
}


def test_gemini_parses_valid_json(monkeypatch):
    monkeypatch.setattr(review, "_post_json", lambda *a, **k: {
        "candidates": [{"content": {"parts": [{"text": json.dumps({
            "verdict": "supports", "summary": "Trend is aligned.", "risk_flags": []
        })}]}}]
    })
    result = review.review_with_gemini(SAMPLE, "fake-key")
    assert result["status"] == "ok"
    assert result["verdict"] == "supports"


def test_groq_parses_valid_json(monkeypatch):
    monkeypatch.setattr(review, "_post_json", lambda *a, **k: {
        "choices": [{"message": {"content": json.dumps({
            "verdict": "uncertain", "summary": "Wait for more evidence.", "risk_flags": ["short history"]
        })}}]
    })
    result = review.review_with_groq(SAMPLE, "fake-key")
    assert result["verdict"] == "uncertain"
    assert result["risk_flags"] == ["short history"]


def test_invalid_verdict_is_rejected():
    with pytest.raises(AIReviewError, match="unsupported verdict"):
        review._validate_review({"verdict": "CALL", "summary": "buy", "risk_flags": []})


def test_missing_keys_do_not_call_providers(monkeypatch):
    monkeypatch.setattr(review, "_post_json", lambda *a, **k: pytest.fail("unexpected API call"))
    result = review.review_signal_with_models(SAMPLE)
    assert result["consensus"] == "unavailable"
    assert result["reviews"]["Gemini"]["status"] == "not_configured"


def test_gemini_uses_current_default_model_and_normalizes_legacy_name(monkeypatch):
    calls = []

    def fake_post(url, headers, payload):
        calls.append(url)
        return {"candidates": [{"content": {"parts": [{"text": json.dumps({
            "verdict": "uncertain", "summary": "Insufficient evidence.", "risk_flags": []
        })}]}}]}

    monkeypatch.setattr(review, "_post_json", fake_post)
    review.review_with_gemini(SAMPLE, "fake-key")
    review.review_with_gemini(SAMPLE, "fake-key", "models/gemini-2.5-flash")
    assert calls == [
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
    ]


def test_claude_parses_valid_json_and_receives_prior_reviews(monkeypatch):
    calls = []

    def fake_post(url, headers, payload):
        calls.append((url, headers, payload))
        return {"content": [{"type": "text", "text": json.dumps({
            "verdict": "supports", "summary": "Evidence is directionally consistent.", "risk_flags": []
        })}]}

    monkeypatch.setattr(review, "_post_json", fake_post)
    result = review.review_with_claude(
        SAMPLE, "fake-key", prior_reviews={"Gemini": {"verdict": "supports"}}
    )
    assert result["status"] == "ok"
    assert result["verdict"] == "supports"
    assert calls[0][0] == "https://api.anthropic.com/v1/messages"
    assert calls[0][1]["anthropic-version"] == "2023-06-01"
    assert "Gemini" in calls[0][2]["messages"][0]["content"]


def test_claude_missing_key_is_disabled():
    assert review.review_with_claude(SAMPLE, "") == {"status": "not_configured"}


def test_three_model_agreement_requires_all_three(monkeypatch):
    def fake_gemini(*args, **kwargs):
        return {"status": "ok", "verdict": "supports", "summary": "yes", "risk_flags": []}
    def fake_groq(*args, **kwargs):
        return {"status": "ok", "verdict": "supports", "summary": "yes", "risk_flags": []}
    def fake_claude(*args, **kwargs):
        return {"status": "ok", "verdict": "conflicts", "summary": "no", "risk_flags": []}

    monkeypatch.setattr(review, "review_with_gemini", fake_gemini)
    monkeypatch.setattr(review, "review_with_groq", fake_groq)
    monkeypatch.setattr(review, "review_with_claude", fake_claude)
    result = review.review_signal_with_models(SAMPLE, "g", "q", "c")
    assert result["consensus"] == "mixed_or_insufficient"
    assert result["reviews"]["Claude"]["verdict"] == "conflicts"
