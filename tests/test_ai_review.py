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


def test_two_model_agreement_requires_both(monkeypatch):
    def fake_gemini(*args, **kwargs):
        return {"status": "ok", "verdict": "supports", "summary": "yes", "risk_flags": []}
    def fake_groq(*args, **kwargs):
        return {"status": "ok", "verdict": "supports", "summary": "yes", "risk_flags": []}

    monkeypatch.setattr(review, "review_with_gemini", fake_gemini)
    monkeypatch.setattr(review, "review_with_groq", fake_groq)
    result = review.review_signal_with_models(SAMPLE, "g", "q")
    assert result["consensus"] == "supports"
    assert set(result["reviews"]) == {"Gemini", "Groq"}


def test_two_model_disagreement_is_not_consensus(monkeypatch):
    def fake_gemini(*args, **kwargs):
        return {"status": "ok", "verdict": "supports", "summary": "yes", "risk_flags": []}
    def fake_groq(*args, **kwargs):
        return {"status": "ok", "verdict": "conflicts", "summary": "no", "risk_flags": []}

    monkeypatch.setattr(review, "review_with_gemini", fake_gemini)
    monkeypatch.setattr(review, "review_with_groq", fake_groq)
    result = review.review_signal_with_models(SAMPLE, "g", "q")
    assert result["consensus"] == "mixed_or_insufficient"


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("ar", "Write summary and risk_flags in Arabic."),
        ("en", "Write summary and risk_flags in English."),
    ],
)
def test_prompt_uses_selected_response_language(language, expected):
    assert expected in review._prompt(SAMPLE, language)



def test_prompt_defaults_to_english():
    assert "Write summary and risk_flags in English." in review._prompt(SAMPLE)
