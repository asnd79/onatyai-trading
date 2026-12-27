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


def test_claude_parses_valid_json(monkeypatch):
    monkeypatch.setattr(review, "_post_json", lambda *a, **k: {
        "content": [{"type": "text", "text": json.dumps({
            "verdict": "conflicts", "summary": "Momentum is mixed.", "risk_flags": ["indicator conflict"]
        })}]
    })
    result = review.review_with_claude(SAMPLE, "fake-key")
    assert result["status"] == "ok"
    assert result["verdict"] == "conflicts"


def test_claude_request_uses_anthropic_messages_api(monkeypatch):
    calls = []

    def fake_post(url, headers, payload):
        calls.append((url, headers, payload))
        return {"content": [{"type": "text", "text": json.dumps({
            "verdict": "supports", "summary": "Evidence aligns.", "risk_flags": []
        })}]}

    monkeypatch.setattr(review, "_post_json", fake_post)
    review.review_with_claude(SAMPLE, "secret-key")
    assert calls[0][0] == "https://api.anthropic.com/v1/messages"
    assert calls[0][1]["x-api-key"] == "secret-key"
    assert calls[0][2]["model"] == "claude-sonnet-5-6"


def test_consensus_supports_three_reviewers(monkeypatch):
    monkeypatch.setattr(review, "review_with_gemini", lambda *a: {"status": "ok", "verdict": "supports"})
    monkeypatch.setattr(review, "review_with_groq", lambda *a: {"status": "ok", "verdict": "supports"})
    monkeypatch.setattr(review, "review_with_claude", lambda *a: {"status": "ok", "verdict": "supports"})
    result = review.review_signal_with_models(SAMPLE, "g", "q", claude_key="c")
    assert result["consensus"] == "supports"
    assert result["reviews"]["Claude"]["verdict"] == "supports"
