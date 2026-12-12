"""Tiny Groq client (OpenAI-compatible API). Every caller has a non-LLM fallback."""

import json
import logging

import httpx

from ..config import get_settings

log = logging.getLogger(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def llm_enabled() -> bool:
    return bool(get_settings().groq_api_key)


def chat(messages: list[dict], *, json_mode: bool = False, max_tokens: int = 600, temperature: float = 0.2) -> str | None:
    s = get_settings()
    if not s.groq_api_key:
        return None
    body: dict = {
        "model": s.groq_model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    try:
        r = httpx.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {s.groq_api_key}"},
            json=body,
            timeout=40,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    except Exception as e:  # noqa: BLE001
        log.warning("Groq request failed: %s", e)
        return None


def chat_json(messages: list[dict], max_tokens: int = 900) -> dict | None:
    out = chat(messages, json_mode=True, max_tokens=max_tokens)
    if not out:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        start, end = out.find("{"), out.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(out[start : end + 1])
            except json.JSONDecodeError:
                pass
    log.warning("Groq returned invalid JSON")
    return None
