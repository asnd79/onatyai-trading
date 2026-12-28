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



def review_with_claude(result: dict, api_key: str, model: str = "claude-sonnet-4-20250514",
                       prior_reviews: dict | None = None) -> dict:
    if not api_key:
        return {"status": "not_configured"}
    prompt = _prompt(result)
    if prior_reviews:
        prompt += "\\nPreliminary independent AI reviews (opinions, not facts): " + json.dumps(prior_reviews, ensure_ascii=False)
        prompt += "\\nCritically compare them using only the supplied numerical evidence. Consensus is not proof."
    payload = {
        "model": model,
        "max_tokens": 350,
        "temperature": 0.1,
        "system": "You are a cautious independent strategic reviewer. Do not predict guaranteed outcomes or issue trade instructions. Return valid JSON only.",
        "messages": [{"role": "user", "content": prompt}],
    }
    data = _post_json(
        "https://api.anthropic.com/v1/messages",
        {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
        payload,
    )
    try:
        raw = "".join(block["text"] for block in data["content"]
                      if isinstance(block, dict) and block.get("type") == "text")
        parsed = json.loads(raw)
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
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


def review_signal_with_models(
    result: dict, gemini_key: str = "", groq_key: str = "", claude_key: str = "",
    gemini_model: str = "gemini-3.5-flash-lite",
    groq_model: str = "openai/gpt-oss-20b",
    claude_model: str = "claude-sonnet-4-20250514",
) -> dict:
    reviews = {}
    for name, fn, key, model in (
        ("Gemini", review_with_gemini, gemini_key, gemini_model),
        ("Groq", review_with_groq, groq_key, groq_model),
    ):
        if not key:
            reviews[name] = {"status": "not_configured"}
            continue
        try:
            reviews[name] = fn(result, key, model)
        except Exception as exc:
            reviews[name] = {"status": "unavailable", "message": str(exc)[:300]}

    preliminary = {
        name: {key: value for key, value in item.items()
               if key in {"status", "verdict", "summary", "risk_flags"}}
        for name, item in reviews.items()
    }
    if not claude_key:
        reviews["Claude"] = {"status": "not_configured"}
    else:
        try:
            reviews["Claude"] = review_with_claude(
                result, claude_key, claude_model, prior_reviews=preliminary
            )
        except Exception as exc:
            reviews["Claude"] = {"status": "unavailable", "message": str(exc)[:300]}

    usable = [item["verdict"] for item in reviews.values() if item.get("status") == "ok"]
    consensus = usable[0] if len(usable) == 3 and len(set(usable)) == 1 else (
        "unavailable" if not usable else "mixed_or_insufficient"
    )
    return {
        "reviews": reviews,
        "consensus": consensus,
        "note": "AI reviews are commentary only. Claude critiques preliminary opinions, but no AI model can override the deterministic technical signal.",
    }
