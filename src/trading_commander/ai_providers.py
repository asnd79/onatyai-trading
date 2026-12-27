from __future__ import annotations

import json
import re

from trading_commander.schemas import ModelAssessment


def _json_object(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^\`\`\`(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*\`\`\`$", "", cleaned)
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"AI provider did not return valid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("AI response must be a JSON object.")
    return value


def _prompt(snapshot: dict, features: dict) -> str:
    return (
        "You are one independent analyst in a research-only 1-minute market study. "
        "Use only the supplied completed OHLC candles and calculated indicators. "
        "Do not claim certainty, do not invent live facts, and do not treat confidence "
        "as a calibrated probability. Return exactly one JSON object with keys "
        "snapshot_id, direction (CALL, PUT, or NO TRADE), rationale, confidence "
        "(number from 0 to 1). Choose NO TRADE when evidence is mixed, weak, stale, "
        "or insufficient. This is not a request to execute a trade.\n\n"
        + json.dumps({"snapshot": snapshot, "technical_features": features}, ensure_ascii=False)
    )


def assess_with_openai(snapshot: dict, features: dict, api_key: str, model: str) -> ModelAssessment:
    from openai import OpenAI

    client = OpenAI(api_key=api_key, timeout=25, max_retries=1)
    response = client.responses.create(
        model=model,
        input=_prompt(snapshot, features),
    )
    return ModelAssessment.model_validate(_json_object(response.output_text))


def assess_with_claude(snapshot: dict, features: dict, api_key: str, model: str) -> ModelAssessment:
    from anthropic import Anthropic

    client = Anthropic(api_key=api_key, timeout=25, max_retries=1)
    response = client.messages.create(
        model=model,
        max_tokens=500,
        messages=[{"role": "user", "content": _prompt(snapshot, features)}],
    )
    text = "\n".join(block.text for block in response.content if getattr(block, "type", "") == "text")
    return ModelAssessment.model_validate(_json_object(text))
