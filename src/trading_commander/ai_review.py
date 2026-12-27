from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class AIReviewError(RuntimeError):
    pass


def _post_json(url: str, headers: dict, payload: dict) -> dict:
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json", "User-Agent": "AI-Trading-Commander/1.0"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=18) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise AIReviewError(f"Provider HTTP {exc.code}: {body[:300]}") from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise AIReviewError(f"Provider connection/response error: {exc}") from exc
    if not isinstance(data, dict):
        raise AIReviewError("Provider returned an unexpected response.")
    return data


def _prompt(result: dict) -> str:
    features = result.get("features", {})
    # Send only numerical indicators and the deterministic engine's conclusion.
    evidence = {
        "instrument": result.get("snapshot", {}).get("symbol"),
        "venue": "Pocket Option OTC",
        "timeframe_seconds": features.get("timeframe_seconds"),
        "price": features.get("price"),
        "sma_5": features.get("sma_5"),
        "sma_20": features.get("sma_20"),
        "rsi_14": features.get("rsi_14"),
        "change_1m_pct": features.get("change_1m_pct"),
        "change_5m_pct": features.get("change_5m_pct"),
        "range_14_pct": features.get("range_14_pct"),
        "feed_age_seconds": features.get("feed_age_seconds"),
        "completed_bars": features.get("completed_bars"),
        "technical_decision": result.get("decision"),
        "technical_reason": result.get("reason"),
    }
    return (
        "Review this experimental Pocket Option OTC technical snapshot. "
        "Do not invent prices, indicators, news, or future outcomes. "
        "Do not issue a trade instruction and do not change the deterministic signal. "
        "Return JSON only with keys verdict (supports, uncertain, or conflicts), "
        "summary (one short sentence), and risk_flags (array of short strings). "
        "If evidence is insufficient, choose uncertain. Data: "
        + json.dumps(evidence, ensure_ascii=False)
    )


def review_with_gemini(result: dict, api_key: str, model: str = "gemini-3.5-flash-lite") -> dict:
    if not api_key:
        return {"status": "not_configured"}
    payload = {
        "contents": [{"parts": [{"text": _prompt(result)}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }
    model = model.removeprefix("models/")
    if model == "gemini-2.5-flash":
        model = "gemini-3.5-flash-lite"
    data = _post_json(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        {"x-goog-api-key": api_key},
        payload,
    )
    try:
        raw = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(raw)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise AIReviewError("Gemini response was not valid review JSON.") from exc
    return _validate_review(parsed)


def review_with_groq(result: dict, api_key: str, model: str = "openai/gpt-oss-20b") -> dict:
    if not api_key:
        return {"status": "not_configured"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a cautious technical-analysis reviewer. Return valid JSON only."},
            {"role": "user", "content": _prompt(result)},
        ],
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
    }
    data = _post_json(
        "https://api.groq.com/openai/v1/chat/completions",
        {"Authorization": f"Bearer {api_key}"},
        payload,
    )
    try:
        raw = data["choices"][0]["message"]["content"]
        parsed = json.loads(raw)
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise AIReviewError("Groq response was not valid review JSON.") from exc
    return _validate_review(parsed)



def review_with_claude(result: dict, api_key: str, model: str = "claude-sonnet-5-6") -> dict:
    if not api_key:
        return {"status": "not_configured"}
    payload = {
        "model": model,
        "max_tokens": 350,
        "system": "You are an independent, cautious technical-analysis reviewer. Return valid JSON only. Do not give trade instructions.",
        "messages": [{"role": "user", "content": _prompt(result)}],
    }
    data = _post_json(
        "https://api.anthropic.com/v1/messages",
        {"x-api-key": api_key, "anthropic-version": "2026-10-21"},
        payload,
    )
    try:
        blocks = data["content"]
        raw = next(block["text"] for block in blocks if block.get("type") == "text")
        # Be tolerant of a provider wrapping JSON in a Markdown fence.
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        parsed = json.loads(raw)
    except (KeyError, IndexError, TypeError, StopIteration, json.JSONDecodeError) as exc:
        raise AIReviewError("Claude response was not valid review JSON.") from exc
    return _validate_review(parsed)


def _validate_review(value: dict) -> dict:
    if not isinstance(value, dict):
        raise AIReviewError("AI review must be a JSON object.")
    verdict = value.get("verdict")
    if verdict not in {"supports", "uncertain", "conflicts"}:
        raise AIReviewError("AI review returned an unsupported verdict.")
    summary = value.get("summary")
    flags = value.get("risk_flags", [])
    if not isinstance(summary, str) or not isinstance(flags, list):
        raise AIReviewError("AI review fields have invalid types.")
    return {
        "status": "ok",
        "verdict": verdict,
        "summary": summary[:400],
        "risk_flags": [str(flag)[:160] for flag in flags[:6]],
    }


def review_signal_with_models(result: dict, gemini_key: str = "", groq_key: str = "",
                              gemini_model: str = "gemini-3.5-flash-lite",
                              groq_model: str = "openai/gpt-oss-20b",
                              claude_key: str = "", claude_model: str = "claude-sonnet-5-6") -> dict:
    reviews = {}
    for name, fn, key, model in (
        ("Gemini", review_with_gemini, gemini_key, gemini_model),
        ("Groq", review_with_groq, groq_key, groq_model),
        ("Claude", review_with_claude, claude_key, claude_model),
    ):
        if not key:
            reviews[name] = {"status": "not_configured"}
            continue
        try:
            reviews[name] = fn(result, key, model)
        except Exception as exc:
            # Never expose request headers or API keys in the UI.
            reviews[name] = {"status": "unavailable", "message": str(exc)[:300]}
    usable = [item["verdict"] for item in reviews.values() if item.get("status") == "ok"]
    if len(usable) >= 2 and all(verdict == usable[0] for verdict in usable):
        consensus = usable[0]
    elif len(usable) == 0:
        consensus = "unavailable"
    else:
        consensus = "mixed_or_insufficient"
    return {
        "reviews": reviews,
        "consensus": consensus,
        "note": "AI reviews are commentary only and never override the deterministic technical signal.",
    }
